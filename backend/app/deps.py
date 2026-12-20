import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise _UNAUTHORIZED
    try:
        claims = decode_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise _UNAUTHORIZED from None
    user = db.get(User, claims["sub"])
    if user is None or not user.is_active:
        raise _UNAUTHORIZED
    return user


CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "sentinelai"


def require_csrf_header(x_requested_with: str | None = Header(default=None)) -> None:
    """Cookie-authenticated endpoints need a custom header.

    A cross-site form can't set custom headers, and a cross-site fetch that sets one
    triggers a CORS preflight our allowlist rejects. Layered on top of SameSite=Strict.
    """
    if x_requested_with != CSRF_VALUE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing CSRF header")
