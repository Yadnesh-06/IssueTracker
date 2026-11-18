import hashlib
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import InvalidRefreshTokenError, verify_refresh_token
from app.models.refresh_session import RefreshSession


def hash_refresh_token(token: str) -> str:
    """Return a SHA-256 hash of the refresh JWT."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_refresh_session(
    db: Session,
    *,
    user_id: UUID,
    token: str,
) -> RefreshSession:
    """Stage a new refresh-session record in the current transaction."""
    settings = get_settings()

    session = RefreshSession(
        user_id=user_id,
        token_hash=hash_refresh_token(token),
        expires_at=datetime.now(UTC)
        + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
    )

    db.add(session)
    db.flush()

    return session


def get_active_refresh_session(
    db: Session,
    *,
    token: str,
) -> RefreshSession:
    """Lock and validate a refresh session before consumption."""
    session = db.scalar(
        select(RefreshSession)
        .where(RefreshSession.token_hash == hash_refresh_token(token))
        .with_for_update()
    )

    if session is None:
        raise InvalidRefreshTokenError()

    if session.used_at is not None or session.revoked_at is not None:
        raise InvalidRefreshTokenError()

    if session.expires_at <= datetime.now(UTC):
        raise InvalidRefreshTokenError()

    return session


def revoke_refresh_session(db: Session, *, token: str) -> None:
    """Revoke the current refresh session during logout."""

    try:
        user_id = verify_refresh_token(token)

        session = get_active_refresh_session(
            db,
            token=token,
        )

        if session.user_id != user_id:
            raise InvalidRefreshTokenError()

        session.revoked_at = datetime.now(UTC)
        db.commit()

    except InvalidRefreshTokenError:
        db.rollback()
        # Logout remains idempotent when the token is expired,
        # missing from the database, or already consumed.

    except Exception:
        db.rollback()
        raise
