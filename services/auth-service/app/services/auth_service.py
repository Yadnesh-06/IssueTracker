from datetime import UTC, datetime

from sqlalchemy import func, or_, select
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

    identifier = data.email.strip().lower()
    user = db.scalar(
        select(User).where(
            or_(
                func.lower(User.email) == identifier,
                func.lower(User.username) == identifier,
            )
        )
    )

    if user is None:
        verify_password(data.password, DUMMY_HASH)
        raise InvalidCredentialsError()

    if not verify_password(data.password, user.password_hash):
        raise InvalidCredentialsError()

    # Disabled and soft-deleted users cannot log in.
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

    try:
        token_user_id = verify_refresh_token(refresh_token)
        token_version = decode_refresh_token_version(refresh_token)

        if token_user_id != user.id or token_version != user.token_version:
            raise InvalidRefreshTokenError()

        create_refresh_session(
            db,
            user_id=user.id,
            token=refresh_token,
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
    )


def refresh_users_session(
    db: Session,
    refresh_token: str,
) -> TokenPair:
    """Atomically rotate a single-use, versioned refresh token."""

    user_id = verify_refresh_token(refresh_token)

    try:
        # Lock the existing refresh-session record.
        old_session = get_active_refresh_session(
            db,
            token=refresh_token,
        )

        # The database session must belong to the JWT user.
        if old_session.user_id != user_id:
            raise InvalidRefreshTokenError()

        user = db.scalar(select(User).where(User.id == user_id))

        # Disabled and soft-deleted users cannot refresh tokens.
        if user is None or user.status != UserStatus.ACTIVE:
            raise InvalidRefreshTokenError()

        # Reject refresh tokens issued before a password reset.
        token_version = decode_refresh_token_version(refresh_token)
        if token_version != user.token_version:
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

        # Create the replacement refresh session.
        new_session = create_refresh_session(
            db,
            user_id=user.id,
            token=new_refresh_token,
        )

        # Consume the previous refresh token.
        old_session.used_at = datetime.now(UTC)
        old_session.replaced_by_id = new_session.id

        # Commit both changes atomically.
        db.commit()

        return TokenPair(
            access_token=access_token,
            refresh_token=new_refresh_token,
        )

    except Exception:
        db.rollback()
        raise
