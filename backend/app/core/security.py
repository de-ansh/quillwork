"""Signed cookies, encryption at rest, and the cross-site request check."""
import hashlib
import hmac
import time

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request

from app.core.config import get_settings

SESSION_COOKIE = "qw_session"


def sign(value: str) -> str:
    key = get_settings().secret_key.encode()
    return value + "." + hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def unsign(signed: str | None) -> str | None:
    """The value if we signed it, else None."""
    value, _, sig = (signed or "").rpartition(".")
    if not value:
        return None
    want = hmac.new(get_settings().secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()
    return value if hmac.compare_digest(sig, want) else None


def make_session(user_id: int, version: int, now: float | None = None) -> str:
    exp = int((time.time() if now is None else now) + get_settings().session_days * 86400)
    return sign(f"{user_id}:{version}:{exp}")


def read_session(cookie: str | None, now: float | None = None) -> tuple[int, int] | None:
    """(user id, session version) of a valid, unexpired session cookie. The version lets 'sign out everywhere' revoke."""
    parts = (unsign(cookie) or "").split(":")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    if int(parts[2]) <= (time.time() if now is None else now):
        return None
    return int(parts[0]), int(parts[1])


def encrypt(plain: str) -> str:
    return Fernet(get_settings().encryption_key.encode()).encrypt(plain.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return Fernet(get_settings().encryption_key.encode()).decrypt(token.encode()).decode()
    except InvalidToken:
        raise ValueError("cannot decrypt: wrong ENCRYPTION_KEY or corrupted value") from None


def same_origin(request: Request) -> None:
    """CSRF guard for state-changing requests: the browser must say it came from our own pages."""
    if request.headers.get("origin") != get_settings().public_url.rstrip("/"):
        raise HTTPException(403, "Bad origin")
