"""Passwords, login tokens, CSRF tokens and password reset codes."""

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings
from app.core.errors import AuthenticationError

JWT_ALGORITHM = "HS256"  # fixed, so a token cannot choose its own algorithm

# Replaced with a cheap hasher in tests only.
_hasher = PasswordHasher()


@lru_cache
def _dummy_hash() -> str:
    return _hasher.hash("this-is-not-anyones-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Check a password. With no stored hash it still does the work, so timing is similar."""
    try:
        _hasher.verify(password_hash or _dummy_hash(), password)
    except (VerificationError, InvalidHashError):
        return False
    return password_hash is not None


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


# ----- login tokens ---------------------------------------------------------------------------


def create_access_token(user_id: int, token_version: int, settings: Settings) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "ver": token_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expiry_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub", "ver"]},
        )
    except jwt.PyJWTError as error:
        raise AuthenticationError() from error
    return claims


# ----- CSRF -----------------------------------------------------------------------------------


def _csrf_signature(nonce: str, user_id: int, settings: Settings) -> str:
    key = b"csrf:" + settings.jwt_secret.get_secret_value().encode()
    return hmac.new(key, f"{user_id}:{nonce}".encode(), hashlib.sha256).hexdigest()


def create_csrf_token(user_id: int, settings: Settings) -> str:
    """A random value signed for one user, so another user's token is useless."""
    nonce = secrets.token_urlsafe(16)
    return f"{nonce}.{_csrf_signature(nonce, user_id, settings)}"


def csrf_token_is_valid(token: str, user_id: int, settings: Settings) -> bool:
    nonce, _, signature = token.partition(".")
    if not nonce or not signature:
        return False
    return hmac.compare_digest(signature, _csrf_signature(nonce, user_id, settings))


# ----- password reset codes --------------------------------------------------------------------

# No 0, O, 1, I or L, so a code read out over the phone is hard to get wrong.
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_reset_code() -> str:
    """Twelve characters in three groups, such as 'K7MQ-2XRD-9TPA' (60 bits of randomness)."""
    chars = [secrets.choice(_CODE_ALPHABET) for _ in range(12)]
    return "-".join("".join(chars[i : i + 4]) for i in range(0, 12, 4))


def normalize_reset_code(code: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", code).upper()


def hash_reset_code(code: str) -> str:
    """Only this hash is stored. The code is random, so a fast hash is enough."""
    return hashlib.sha256(normalize_reset_code(code).encode()).hexdigest()
