
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)

from app.core.config import get_settings

password_hasher = PasswordHasher()
DUMMY_HASH = password_hasher.hash("dummy-password-not-used-for-login")


def hash_password(password: str) -> str:
    """Hash a password using Argon2id."""
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against its Argon2 hash."""
    try:
        return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


@lru_cache
def load_private_key() -> bytes:
    """Load the RSA private signing key."""
    settings = get_settings()
    return settings.JWT_PRIVATE_KEY_PATH.read_bytes()


@lru_cache
def load_public_key() -> bytes:
    """Derive the RSA public key from the private signing key."""
    from cryptography.hazmat.primitives import serialization

    private_key = serialization.load_pem_private_key(
        load_private_key(),
        password=None,
    )
    return private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def create_token(
    user_id: UUID,
    token_type: str,
    expires_delta: timedelta,
) -> str:
    """Create an RS256-signed JWT."""
    now = datetime.now(UTC)
    settings = get_settings()

    payload = {
        "sub": str(user_id),
        "token_type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }

    return jwt.encode(
        payload,
        load_private_key(),
        algorithm=settings.JWT_ALGORITHM,
    )


def create_access_token(user_id: UUID) -> str:
    """Create an access token valid for 15 minutes."""
    settings = get_settings()
    return create_token(
        user_id,
        "access",
        timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(user_id: UUID) -> str:
    """Create a refresh token valid for 7 days."""
    settings = get_settings()
    return create_token(
        user_id,
        "refresh",
        timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
    )


def decode_refresh_token(token: str) -> UUID:
    """Validate a refresh token and return its user ID."""
    settings = get_settings()

    payload = jwt.decode(
        token,
        load_public_key(),
        algorithms=[settings.JWT_ALGORITHM],
    )

    if payload.get("token_type") != "refresh":
        raise jwt.InvalidTokenError("Invalid token type")

    return UUID(payload["sub"])
