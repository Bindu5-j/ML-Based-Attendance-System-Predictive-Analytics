"""Password hashing, JWT tokens and role checks.

Passwords: PBKDF2-HMAC-SHA256 with a random salt and 600,000 iterations (Python standard
library, no compiler needed on Windows). Tokens: signed JWT (HS256) using SECRET_KEY.
Permissions are enforced HERE, on the server - the website/app hiding a button is not security.
"""
import base64
import hashlib
import hmac
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import User

_ITERATIONS = 600_000
_ALGO = "HS256"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(
        _ITERATIONS, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_b64, digest_b64 = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def validate_new_password(password: str) -> None:
    if len(password) < 8 or password.isdigit() or password.isalpha():
        raise HTTPException(422,
                            "Password must be at least 8 characters and contain both letters and numbers")


def _secret() -> str:
    if not settings.SECRET_KEY or len(settings.SECRET_KEY) < 32:
        raise RuntimeError("SECRET_KEY is missing or shorter than 32 characters. Set it in backend/.env "
                           "(see README: python -c \"import secrets; print(secrets.token_urlsafe(48))\").")
    return settings.SECRET_KEY


def create_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=settings.TOKEN_HOURS),
    }
    return jwt.encode(payload, _secret(), algorithm=_ALGO)


# ---------------------------------------------------------------- brute-force protection
_FAILS: dict[str, list[float]] = {}
_LOCK = threading.Lock()
MAX_FAILS = 5
WINDOW_SECONDS = 300


def too_many_failures(username: str) -> bool:
    with _LOCK:
        recent = [t for t in _FAILS.get(username.lower(), []) if time.time() - t < WINDOW_SECONDS]
        _FAILS[username.lower()] = recent
        return len(recent) >= MAX_FAILS


def record_failure(username: str) -> None:
    with _LOCK:
        _FAILS.setdefault(username.lower(), []).append(time.time())


def clear_failures(username: str) -> None:
    with _LOCK:
        _FAILS.pop(username.lower(), None)


# ---------------------------------------------------------------- dependencies
_bearer = HTTPBearer(auto_error=False)


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                     db: Session = Depends(get_db)) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not logged in",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(creds.credentials, _secret(), algorithms=[_ALGO])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please log in again",
                            headers={"WWW-Authenticate": "Bearer"})
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token",
                            headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, int(payload.get("sub", 0)))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or disabled")
    return user


def require_roles(*roles: str):
    """Usage: user: User = Depends(require_roles("admin", "faculty"))"""
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission for this action")
        return user
    return checker


STAFF = ("admin", "faculty")
