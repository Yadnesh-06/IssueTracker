import jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    verify_password,
)
from app.models.user import User, UserStatus
from app.schemas.auth_schema import (
    LoginRequest,
    TokenResponse,
)


class InvalidCredentialsError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


class UserNotActiveError(Exception):
    pass


def login_user(db: Session, data: LoginRequest) -> TokenResponse:
    """Authenticate a user and issue JWT tokens."""

    user = db.scalar(
        select(User).where(
            func.lower(User.username) == data.username.lower()
        )
    )

    if user is None:
        verify_password(data.password, DUMMY_HASH)
        raise InvalidCredentialsError()

    if not verify_password(data.password, user.password_hash):
        raise InvalidCredentialsError()

    if user.status != UserStatus.ACTIVE:
        raise InvalidCredentialsError()

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


def refresh_access_token(
    db: Session,
    refresh_token: str,
) -> TokenResponse:
    """Issue a new access token only for an active user."""

    try:
        user_id = decode_refresh_token(refresh_token)
    except (jwt.InvalidTokenError, ValueError, KeyError) as exc:
        raise InvalidRefreshTokenError() from exc

    user = db.scalar(select(User).where(User.id == user_id))

    if user is None or user.status != UserStatus.ACTIVE:
        raise UserNotActiveError()

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=refresh_token,
    )
