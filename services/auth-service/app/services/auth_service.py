from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import (
    DUMMY_HASH,
    InvalidRefreshTokenError,
    create_access_token,
    create_refresh_token,
    verify_password,
    verify_refresh_token,
)
from app.models.user import User, UserStatus
from app.schemas.auth_schema import LoginRequest, TokenResponse


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid."""


def login_user(db: Session, data: LoginRequest) -> TokenResponse:
    """Authenticate a user and issue JWT tokens."""

    user = db.scalar(
        select(User).where(func.lower(User.username) == data.username.lower())
    )

    if user is None:
        verify_password(data.password, DUMMY_HASH)
        raise InvalidCredentialsError()

    if not verify_password(data.password, user.password_hash):
        raise InvalidCredentialsError()

    if user.status != UserStatus.ACTIVE:
        raise InvalidCredentialsError()

    access_token = create_access_token(
        user_id=user.id,
        username=user.username,
    )

    refresh_token = create_refresh_token(
        user_id=user.id,
        username=user.username,
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


def refresh_users_session(
    db: Session,
    refresh_token: str,
) -> TokenResponse:
    """Issue a new token pair for a valid refresh session."""

    user_id = verify_refresh_token(refresh_token)

    user = db.scalar(select(User).where(User.id == user_id))

    if user is None or user.status != UserStatus.ACTIVE:
        raise InvalidRefreshTokenError()

    access_token = create_access_token(
        user_id=user.id,
        username=user.username,
    )

    new_refresh_token = create_refresh_token(
        user_id=user.id,
        username=user.username,
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
    )
