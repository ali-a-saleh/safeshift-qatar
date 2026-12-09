"""Password hashing (Argon2id) and access tokens (JWT, HS256)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from safeshift.config import Settings

_hasher = PasswordHasher()  # Argon2id with the library's recommended parameters
ALGORITHM = "HS256"


class AuthNotConfiguredError(RuntimeError):
    """SAFESHIFT_JWT_SECRET is not set, so tokens can't be issued or checked."""


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# A real hash of a random string: verifying against it when the email is unknown takes
# as long as a real check, so response time doesn't reveal which emails are registered.
DUMMY_HASH = _hasher.hash("timing-equaliser-not-a-real-password")


def _secret(settings: Settings) -> str:
    if not settings.jwt_secret or len(settings.jwt_secret) < 32:
        raise AuthNotConfiguredError("set SAFESHIFT_JWT_SECRET to at least 32 characters")
    return settings.jwt_secret


def create_access_token(user_id: int, settings: Settings) -> tuple[str, int]:
    """Return (token, lifetime in seconds)."""
    lifetime = timedelta(minutes=settings.jwt_expire_minutes)
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "iat": now, "exp": now + lifetime}
    return jwt.encode(claims, _secret(settings), algorithm=ALGORITHM), int(lifetime.total_seconds())


def decode_access_token(token: str, settings: Settings) -> int | None:
    """User id from a valid, unexpired token; None for anything else."""
    try:
        claims = jwt.decode(
            token, _secret(settings), algorithms=[ALGORITHM], options={"require": ["sub", "exp"]}
        )
        return int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, KeyError):
        return None
