"""Signed values the server hands to a browser and later has to trust.

A signature proves this server issued the value. Each purpose gets its own key, so
a token made for one thing is never accepted for another.
"""

import hashlib
import hmac
import os
import time
from typing import Optional
from uuid import UUID

SESSION_MAX_AGE = 30 * 24 * 3600  # seconds

_SESSION = "session"


def sign(purpose: str, value: str) -> str:
    """Hex signature of value. Raises if SECRET_KEY is missing: never sign with nothing."""
    secret = os.getenv("SECRET_KEY")
    if not secret:
        raise RuntimeError("SECRET_KEY environment variable is not set")
    key = hmac.new(secret.encode(), purpose.encode(), hashlib.sha256).digest()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def is_signed(purpose: str, value: str, signature: str) -> bool:
    """True if signature was made by sign() for the same purpose and value."""
    return hmac.compare_digest(sign(purpose, value).encode(), signature.encode())


def create_session_token(user_id: UUID, now: Optional[float] = None) -> str:
    """Token for the sign-in cookie: user id, expiry and signature."""
    expires = int(time.time() if now is None else now) + SESSION_MAX_AGE
    value = f"{user_id}.{expires}"
    return f"{value}.{sign(_SESSION, value)}"


def read_session_token(token: str, now: Optional[float] = None) -> str:
    """User id from a valid, unexpired token, else an empty string."""
    try:
        user_id, expires, signature = token.split(".")
        if not is_signed(_SESSION, f"{user_id}.{expires}", signature):
            return ""
        if int(expires) <= (time.time() if now is None else now):
            return ""
        return str(UUID(user_id))
    except (ValueError, AttributeError):
        return ""
