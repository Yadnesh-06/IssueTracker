from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)
from cryptography.hazmat.primitives import serialization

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
    """Derive the RSA public key from the private key."""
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
    username: str,
    token_type: str,
    expires_delta: timedelta,
    token_version: int | None = None,
) -> str:
    """Create an RS256-signed JWT with the required claims."""
    settings = get_settings()
    now = datetime.now(UTC)

    payload = {
        "sub": str(user_id),
        "username": username,
        "iat": now,
        "exp": now + expires_delta,
        "type": token_type,
    }

    if token_version is not None:
        payload["token_version"] = token_version

    return jwt.encode(
        payload,
        load_private_key(),
        algorithm=settings.JWT_ALGORITHM,
    )


def create_access_token(user_id: UUID, username: str) -> str:
    """Create a short-lived access token."""
    settings = get_settings()

    return create_token(
        user_id=user_id,
        username=username,
        token_type="access",
        expires_delta=timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(
    user_id: UUID,
    username: str,
    token_version: int = 0,
) -> str:
    """Create a uniquely identifiable, versioned refresh JWT."""
    settings = get_settings()
    now = datetime.now(UTC)

    payload = {
        "sub": str(user_id),
        "username": username,
        "iat": now,
        "exp": now + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
        "type": "refresh",
        "jti": str(uuid4()),
        "token_version": token_version,
    }

    return jwt.encode(
        payload,
        load_private_key(),
        algorithm=settings.JWT_ALGORITHM,
    )


class InvalidRefreshTokenError(Exception):
    """Raised when a refresh token is invalid or expired."""


def _decode_refresh_payload(token: str) -> dict:
    """Verify refresh JWT signature, expiry, type and required claims."""
    settings = get_settings()

    try:
        payload = jwt.decode(
            token,
            load_public_key(),
            algorithms=[settings.JWT_ALGORITHM],
            leeway=30,
            options={
                "require": [
                    "sub",
                    "username",
                    "iat",
                    "exp",
                    "type",
                    "jti",
                ],
            },
        )

        if payload["type"] != "refresh":
            raise InvalidRefreshTokenError()

        username = payload["username"]
        if not isinstance(username, str) or not username.strip():
            raise InvalidRefreshTokenError()

        UUID(payload["jti"])
        UUID(payload["sub"])
        return payload

    except (jwt.PyJWTError, ValueError, TypeError, KeyError) as exc:
        raise InvalidRefreshTokenError() from exc


def verify_refresh_token(token: str) -> UUID:
    """Verify refresh JWT and return its user ID."""
    payload = _decode_refresh_payload(token)
    return UUID(payload["sub"])


def decode_refresh_token(token: str) -> UUID:
    """Validate a refresh token and return its user ID."""
    return verify_refresh_token(token)


def decode_refresh_token_version(token: str) -> int:
    """Return the version embedded in a refresh token."""
    payload = _decode_refresh_payload(token)
    version = payload.get("token_version", 0)

    if not isinstance(version, int) or isinstance(version, bool) or version < 0:
        raise InvalidRefreshTokenError("Invalid token version")

    return version
