from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import (
    DUMMY_HASH,
    InvalidRefreshTokenError,
    create_access_token,
    create_refresh_token,
    decode_refresh_token_version,
    verify_password,
    verify_refresh_token,
)
from app.models.user import User, UserStatus
from app.schemas.auth_schema import LoginRequest, TokenPair
from app.services.refresh_session_service import (
    create_refresh_session,
    get_active_refresh_session,
)


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid."""


def login_user(db: Session, data: LoginRequest) -> TokenPair:
    """Authenticate an active user and persist their refresh session."""

    try:
        user = db.scalar(
            select(User)
            .where(func.lower(User.email) == str(data.email).lower())
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if user is None:
            verify_password(data.password, DUMMY_HASH)
            raise InvalidCredentialsError()

        if not verify_password(
            data.password,
            user.password_hash,
        ):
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
            token_version=user.token_version,
        )

        create_refresh_session(
            db,
            user_id=user.id,
            token=refresh_token,
        )

        db.commit()

        return TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
        )

    except Exception:
        db.rollback()
        raise


def refresh_users_session(
    db: Session,
    refresh_token: str,
) -> TokenPair:
    """Atomically rotate a single-use, versioned refresh token."""

    user_id = verify_refresh_token(refresh_token)

    try:
        # Lock the user first, consistently with password resets.
        user = db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if user is None or user.status != UserStatus.ACTIVE:
            raise InvalidRefreshTokenError()

        token_version = decode_refresh_token_version(refresh_token)

        if token_version != user.token_version:
            raise InvalidRefreshTokenError()

        # Acquire the refresh-session lock after the user lock.
        old_session = get_active_refresh_session(
            db,
            token=refresh_token,
        )

        if old_session.user_id != user_id:
            raise InvalidRefreshTokenError()

        access_token = create_access_token(
            user_id=user.id,
            username=user.username,
        )

        new_refresh_token = create_refresh_token(
            user_id=user.id,
            username=user.username,
            token_version=user.token_version,
        )

        new_session = create_refresh_session(
            db,
            user_id=user.id,
            token=new_refresh_token,
        )

        old_session.used_at = datetime.now(UTC)
        old_session.replaced_by_id = new_session.id

        db.commit()

        return TokenPair(
            access_token=access_token,
            refresh_token=new_refresh_token,
        )

    except Exception:
        db.rollback()
        raise
