"""Password hashing, and creating and checking tokens."""

import hashlib
import secrets
from datetime import timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings
from app.db.types import utc_now

ALGORITHM = "HS256"

_hasher = PasswordHash.recommended()  # Argon2id
# Checked when the email is unknown, so both cases take the same time to answer.
_unknown_user_hash = _hasher.hash(secrets.token_hex())


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Pass None when there is no such user."""
    matches = _hasher.verify(password, password_hash or _unknown_user_hash)
    return matches and password_hash is not None


def create_access_token(user_id: int, settings: Settings) -> str:
    """Holds only the user ID and expiry. Role and permissions are read from the database."""
    expires = utc_now() + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode(
        {"sub": str(user_id), "exp": expires}, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM
    )


def read_access_token(token: str, settings: Settings) -> int | None:
    """Return the user ID, or None if the token is expired, altered or not ours."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
        return int(payload["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    """A fast hash is enough here: the token is long and random, unlike a password."""
    return hashlib.sha256(token.encode()).hexdigest()
