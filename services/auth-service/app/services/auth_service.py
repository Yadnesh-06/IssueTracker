from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    create_refresh_token,
    verify_password,
)
from app.models.user import User, UserStatus
from app.schemas.auth_schema import LoginRequest, TokenResponse


class InvalidCredentialsError(Exception):
    pass


def login_user(db: Session, data: LoginRequest) -> TokenResponse:
    """Authenticate a user and issue JWT Tokens."""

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

    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)

    return TokenResponse(access_token=access_token, refresh_token=refresh_token)
