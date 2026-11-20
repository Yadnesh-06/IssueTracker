import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.password_reset import PasswordResetToken
from app.models.user import User, UserStatus
from app.schemas.auth_schema import (
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.services.email_service import (
    EmailDeliveryError,
    send_password_reset_email,
)

logger = logging.getLogger(__name__)


class InvalidPasswordResetTokenError(Exception):
    """Raised when a reset token is invalid, expired, or already used."""


def _hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def request_password_reset(
    db: Session,
    data: ForgotPasswordRequest,
) -> None:
    """Issue a reset token and send an email without revealing account existence."""

    settings = get_settings()
    normalized_email = str(data.email).lower()

    user = db.scalar(
        select(User).where(
            func.lower(User.email) == normalized_email,
            User.status == UserStatus.ACTIVE,
        )
    )

    # Unknown, disabled, and deleted accounts receive the same API response.
    if user is None:
        return

    now = datetime.now(UTC)

    # Invalidate previously issued, unused tokens for this user.
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )

    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_reset_token(raw_token)

    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=now
        + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
    )

    try:
        db.add(reset_token)
        db.flush()

        separator = "&" if "?" in settings.PASSWORD_RESET_URL else "?"
        reset_url = (
            f"{settings.PASSWORD_RESET_URL}{separator}{urlencode({'token': raw_token})}"
        )

        send_password_reset_email(user.email, reset_url)

        db.commit()

    except EmailDeliveryError:
        db.rollback()

        # Do not expose account existence or email delivery details to callers.
        logger.exception("Password reset email delivery failed")
    except Exception:
        db.rollback()
        raise


def reset_password(
    db: Session,
    data: ResetPasswordRequest,
) -> None:
    """Atomically consume a reset token and update the user's password."""

    now = datetime.now(UTC)
    token_hash = _hash_reset_token(data.token)

    try:
        # Only one concurrent request can successfully consume this token.
        result = db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
            .values(used_at=now)
            .returning(PasswordResetToken.user_id)
        )

        user_id = result.scalar_one_or_none()

        if user_id is None:
            raise InvalidPasswordResetTokenError()

        user = db.scalar(select(User).where(User.id == user_id).with_for_update())

        if user is None or user.status != UserStatus.ACTIVE:
            raise InvalidPasswordResetTokenError()

        user.password_hash = hash_password(data.new_password)
        user.token_version += 1

        # Invalidate any other outstanding reset tokens for this user.
        db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )

        db.commit()

    except Exception:
        db.rollback()
        raise
