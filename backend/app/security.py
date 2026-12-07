"""Password hashes and session tokens (NFR-06)."""

from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

from app.config import get_settings

ALGORITHM = "HS256"
_hasher = PasswordHasher()
# Verified when the login is unknown, so both cases take about the same time.
DUMMY_HASH = _hasher.hash("unknown-login")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (Argon2Error, InvalidHashError):
        return False


def _secret() -> str:
    secret = get_settings().jwt_secret
    if len(secret) < 32:
        raise RuntimeError(
            "JWT_SECRET must be set to at least 32 characters, for example from: "
            "openssl rand -hex 32"
        )
    return secret


def check_secret() -> None:
    """Called at startup, so that a weak secret stops the API instead of breaking sign-in."""
    _secret()


def create_token(user_id: int, version: int) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "ver": version,
        "iat": now,
        "exp": now + timedelta(minutes=get_settings().session_minutes),
    }
    return jwt.encode(payload, _secret(), algorithm=ALGORITHM)


def decode_token(token: str) -> tuple[int, int] | None:
    """Return (user id, token version), or None for an invalid or expired token."""
    try:
        payload = jwt.decode(
            token, _secret(), algorithms=[ALGORITHM], options={"require": ["sub", "ver", "exp"]}
        )
        return int(payload["sub"]), int(payload["ver"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None
