import logging
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user, require_csrf_header
from app.models import RefreshToken, User, _uuid, utcnow
from app.ratelimit import SlidingWindowLimiter
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut
from app.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    needs_rehash,
    new_refresh_token,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger(__name__)

_settings = get_settings()
login_limiter_email = SlidingWindowLimiter(_settings.login_max_attempts, _settings.login_window_seconds)
login_limiter_ip = SlidingWindowLimiter(_settings.login_max_attempts * 4, _settings.login_window_seconds)
register_limiter_ip = SlidingWindowLimiter(10, 60 * 60)

_BAD_CREDS = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")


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
    raw, digest = new_refresh_token()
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


def _end_login(db: Session, raw_token: str | None) -> None:
    """Ends the login that this cookie belongs to, if there is one."""
    if raw_token:
        family = select(RefreshToken.family_id).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        if family_id := db.scalar(family):
            _revoke_family(db, family_id)


def _reuse_detected(db: Session, family_id: str) -> JSONResponse:
    """A rotated token was used again, so someone has a stolen copy. Kill the whole login session."""
    log.warning("stolen refresh token", extra={"fields": {"family_id": family_id}})
    _revoke_family(db, family_id)
    db.commit()
    return _reject_refresh("Session revoked")


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)) -> User:
    ip = _client_ip(request)
    if wait := register_limiter_ip.hit(ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many sign-ups", headers={"Retry-After": str(wait)})

    user = User(email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # Known trade-off: this reveals the email is taken. Mitigated by the rate limit above;
        # the full fix is email verification with an identical response either way.
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered") from None
    return user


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

    login_limiter_email.reset(email_key)
    login_limiter_ip.undo(ip_key)  # only failures count
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)

    _end_login(db, sentinel_rt)  # the new cookie replaces this one, so signing out couldn't end that login any more
    raw, session = _issue_refresh(db, user.id, family_id=_uuid(), user_agent=request.headers.get("user-agent"))
    db.commit()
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

    current = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(sentinel_rt)))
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
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user
