import logging
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import mail
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user, require_csrf_header
from app.models import EmailCode, RefreshToken, User, _uuid, utcnow
from app.ratelimit import SlidingWindowLimiter
from app.schemas import CodeIn, CodeSentOut, ForgotIn, LoginIn, RegisterIn, ResetIn, TokenOut, UserOut
from app.security import (
    create_access_token,
    hash_password,
    hash_token,
    needs_rehash,
    new_code,
    new_token,
    verify_password,
)

Purpose = Literal["register", "reset"]  # what a mailed code is for

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger(__name__)

_settings = get_settings()
login_limiter_email = SlidingWindowLimiter(_settings.login_max_attempts, _settings.login_window_seconds)
login_limiter_ip = SlidingWindowLimiter(_settings.login_max_attempts * 4, _settings.login_window_seconds)
# Against filling a stranger's mailbox, guessing codes all day, and using up what the mail server allows per day
mail_limiter_email = SlidingWindowLimiter(3, 15 * 60)
mail_limiter_ip = SlidingWindowLimiter(10, 60 * 60)

_BAD_CREDS = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
_CODE_GONE = HTTPException(status_code=status.HTTP_410_GONE, detail="This code doesn't work any more")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    s = get_settings()
    response.set_cookie(
        key=s.refresh_cookie_name,
        value=raw_token,
        max_age=s.refresh_token_ttl_seconds,
        path=s.refresh_cookie_path,  # cookie only ever sent to /api/auth/*
        httponly=True,  # not readable by JS, so XSS can't exfiltrate it
        secure=s.cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(
        key=s.refresh_cookie_name, path=s.refresh_cookie_path, httponly=True, secure=s.cookie_secure, samesite="strict"
    )


def _reject_refresh(detail: str) -> JSONResponse:
    """401 that also wipes the browser's refresh cookie (HTTPException would drop Set-Cookie)."""
    resp = JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": detail})
    _clear_refresh_cookie(resp)
    return resp


def _issue_refresh(db: Session, user_id: str, family_id: str, user_agent: str | None) -> tuple[str, RefreshToken]:
    raw, digest = new_token()
    rt = RefreshToken(
        user_id=user_id,
        token_hash=digest,
        family_id=family_id,
        expires_at=utcnow() + timedelta(seconds=get_settings().refresh_token_ttl_seconds),
        user_agent=(user_agent or "")[:255] or None,
    )
    db.add(rt)
    return raw, rt


def _revoke_family(db: Session, family_id: str) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def _end_all_logins(db: Session, user_id: str) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def _end_login(db: Session, raw_token: str | None) -> None:
    """Ends the login that this cookie belongs to, if there is one."""
    if raw_token:
        family = select(RefreshToken.family_id).where(RefreshToken.token_hash == hash_token(raw_token))
        if family_id := db.scalar(family):
            _revoke_family(db, family_id)


def _reuse_detected(db: Session, family_id: str) -> JSONResponse:
    """A rotated token was used again, so someone has a stolen copy. Kill the whole login session."""
    log.warning("stolen refresh token", extra={"fields": {"family_id": family_id}})
    _revoke_family(db, family_id)
    db.commit()
    return _reject_refresh("Session revoked")


def _mail_code(db: Session, request: Request, purpose: Purpose, email: str, password: str | None = None) -> CodeSentOut:
    """Only the text of the mail depends on whether the address has an account. The answer and the time it takes would
    tell a stranger, so both stay the same."""
    ip = _client_ip(request)
    wait = mail_limiter_ip.hit(ip)
    if not wait and (wait := mail_limiter_email.hit(email)):
        mail_limiter_ip.undo(ip)  # or asking again and again for one address would use up the limit for everyone
    if wait:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many mails", headers={"Retry-After": str(wait)})

    has_account = db.scalar(select(User.id).where(User.email == email)) is not None
    ticket, digest = new_token()
    code = new_code()
    waiting = EmailCode(
        ticket_hash=digest,
        purpose=purpose,
        email=email,
        password_hash=hash_password(password) if password else None,
        code_hash=hash_password(code),
        expires_at=utcnow() + timedelta(minutes=10),
    )
    db.execute(delete(EmailCode).where(EmailCode.expires_at <= utcnow()))
    db.add(waiting)
    db.commit()

    subject, text = mail.TEXTS[purpose, has_account]
    if not mail.send(email, subject, text.format(code=f"{code[:4]}-{code[4:]}")):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The mail couldn't be sent")
    return CodeSentOut(ticket=ticket, in_log=not get_settings().smtp_host)


def _redeem(db: Session, request: Request, purpose: Purpose, given: CodeIn) -> tuple[str, str | None]:
    """The address that this code proves, and the password hash that waited with it. The caller has to commit."""
    digest = hash_token(given.ticket)
    # Takes one try before looking at the code, in one step: parallel guesses would all see the same number of tries.
    waiting = db.execute(
        update(EmailCode)
        .where(
            EmailCode.ticket_hash == digest,
            EmailCode.purpose == purpose,
            EmailCode.tries_left > 0,
            EmailCode.expires_at > utcnow(),
        )
        .values(tries_left=EmailCode.tries_left - 1)
        .returning(EmailCode.email, EmailCode.password_hash, EmailCode.code_hash, EmailCode.tries_left)
    ).one_or_none()
    db.commit()
    if waiting is None:
        raise _CODE_GONE
    if not verify_password(given.code, waiting.code_hash):
        fields = {"purpose": purpose, "tries_left": waiting.tries_left, "ip": _client_ip(request)}
        log.warning("wrong code", extra={"fields": fields})
        if not waiting.tries_left:
            raise _CODE_GONE
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"This code is wrong. Tries left: {waiting.tries_left}")

    # Of several parallel requests, only one gets to delete it. All other codes for this address end as well: someone
    # who has read the mails could keep one for later.
    ended = delete(EmailCode).where(EmailCode.email == waiting.email).returning(EmailCode.ticket_hash)
    if digest not in db.scalars(ended).all():
        db.rollback()
        raise _CODE_GONE
    return waiting.email, waiting.password_hash


@router.post("/register", response_model=CodeSentOut, status_code=status.HTTP_202_ACCEPTED)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)) -> CodeSentOut:
    """Only mails a code. Otherwise anyone could have an account under a stranger's address."""
    return _mail_code(db, request, "register", body.email, body.password)


@router.post("/confirm", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def confirm(body: CodeIn, request: Request, db: Session = Depends(get_db)) -> User:
    """Creates the account, now that the code has come back."""
    email, password_hash = _redeem(db, request, "register", body)
    user = User(email=email, password_hash=password_hash)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # Someone who can read the mails of this address may know that
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered") from None
    return user


@router.post("/forgot", response_model=CodeSentOut, status_code=status.HTTP_202_ACCEPTED)
def forgot(body: ForgotIn, request: Request, db: Session = Depends(get_db)) -> CodeSentOut:
    """Only mails a code. The old password goes on working until that comes back, or anyone could lock others out."""
    return _mail_code(db, request, "reset", body.email)


@router.post("/reset", status_code=status.HTTP_204_NO_CONTENT)
def reset(body: ResetIn, request: Request, db: Session = Depends(get_db)) -> None:
    email, _ = _redeem(db, request, "reset", body)
    user = db.scalar(select(User).where(User.email == email))
    if user is None:  # its mail had no code in it, so this was one lucky guess out of 656 billion
        raise _CODE_GONE
    user.password_hash = hash_password(body.password)
    _end_all_logins(db, user.id)  # whoever knew the old password may be signed in somewhere
    db.commit()
    log.warning("password reset", extra={"fields": {"user_id": user.id, "ip": _client_ip(request)}})
    login_limiter_email.reset(f"email:{email}")  # too many wrong passwords are why most people come here
    mail.send(email, *mail.PASSWORD_CHANGED)


@router.post("/login", response_model=TokenOut)
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    sentinel_rt: str | None = Cookie(default=None, alias=_settings.refresh_cookie_name),
) -> TokenOut:
    ip = _client_ip(request)
    email_key = f"email:{body.email}"
    ip_key = f"ip:{ip}"
    # Count the attempt before checking the password: the check is slow, and parallel guesses would slip in meanwhile.
    if wait := login_limiter_ip.hit(ip_key) or login_limiter_email.hit(email_key):
        log.warning("login blocked", extra={"fields": {"ip": ip}})
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts", headers={"Retry-After": str(wait)})

    user = db.scalar(select(User).where(User.email == body.email))
    # Always run argon2 verify (dummy hash when user is missing) so timing doesn't leak which emails exist.
    ok = verify_password(body.password, user.password_hash if user else None)
    if not ok or user is None or not user.is_active:
        # Not the typed email: people type passwords into the wrong box.
        log.warning("login failed", extra={"fields": {"user_id": user.id if user else None, "ip": ip}})
        raise _BAD_CREDS

    _end_login(db, sentinel_rt)  # the new cookie replaces this one, so signing out couldn't end that login any more
    raw, session = _issue_refresh(db, user.id, family_id=_uuid(), user_agent=request.headers.get("user-agent"))
    db.flush()  # from here to the commit nobody else can write, so this is the moment to look again:
    if db.scalar(select(User.password_hash).where(User.id == user.id)) != user.password_hash:
        db.rollback()  # the owner has set a new password in the meantime, and that ends all logins with the old one
        raise _BAD_CREDS
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    db.commit()
    login_limiter_email.reset(email_key)
    login_limiter_ip.undo(ip_key)  # only failures count
    log.info("login ok", extra={"fields": {"user_id": user.id, "ip": ip}})

    access, ttl = create_access_token(user.id, session.family_id)
    _set_refresh_cookie(response, raw)
    return TokenOut(access_token=access, expires_in=ttl)


@router.post("/refresh", response_model=TokenOut, dependencies=[Depends(require_csrf_header)])
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    sentinel_rt: str | None = Cookie(default=None, alias=_settings.refresh_cookie_name),
) -> TokenOut | JSONResponse:
    if not sentinel_rt:
        return _reject_refresh("Session expired")

    current = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(sentinel_rt)))
    if current is None:
        return _reject_refresh("Session expired")

    if current.revoked_at is not None:
        return _reuse_detected(db, current.family_id)

    if current.expires_at <= utcnow():
        current.revoked_at = utcnow()
        db.commit()
        return _reject_refresh("Session expired")

    user = db.get(User, current.user_id)
    if user is None or not user.is_active:
        _revoke_family(db, current.family_id)
        db.commit()
        return _reject_refresh("Session expired")

    # Rotate: old token is single-use, new one inherits the family.
    raw, new_rt = _issue_refresh(db, user.id, current.family_id, request.headers.get("user-agent"))
    db.flush()
    # One step on purpose: of several parallel requests with the same token, only one can change NULL to a date.
    claimed = db.scalar(
        update(RefreshToken)
        .where(RefreshToken.id == current.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow(), replaced_by=new_rt.id)
        .returning(RefreshToken.id)
    )
    if claimed is None:
        family_id = current.family_id
        db.rollback()
        return _reuse_detected(db, family_id)
    db.commit()

    access, ttl = create_access_token(user.id, current.family_id)
    _set_refresh_cookie(response, raw)
    return TokenOut(access_token=access, expires_in=ttl)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_csrf_header)])
def logout(
    response: Response,
    db: Session = Depends(get_db),
    sentinel_rt: str | None = Cookie(default=None, alias=_settings.refresh_cookie_name),
) -> Response:
    _end_login(db, sentinel_rt)
    db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    _end_all_logins(db, user.id)
    db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user
