import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.database import SessionLocal
from app.models.password_reset import PasswordResetToken
from app.models.refresh_session import RefreshSession
from app.models.user import User, UserStatus
from app.schemas.auth_schema import (
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.services.email_service import (
    EmailDeliveryError,
    EmailDeliveryUncertainError,
    send_password_reset_email,
)
from app.services.email_verification_service import (
    EmailVerificationError,
    is_email_verified,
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
    """Issue a reset token without revealing account existence."""

    settings = get_settings()
    normalized_email = str(data.email).lower()

    try:
        user = db.scalar(
            select(User).where(
                func.lower(User.email) == normalized_email,
                User.status == UserStatus.ACTIVE,
            )
        )

        # Unknown, disabled and deleted accounts receive
        # the same generic API response.
        if user is None:
            return

        user_id = user.id
        recipient = user.email

        # End the read transaction before making an external call.
        db.rollback()

        if not is_email_verified(recipient):
            return

        # Serialize token issuance with password-reset operations.
        user = db.scalar(
            select(User)
            .where(
                User.id == user_id,
                User.status == UserStatus.ACTIVE,
                User.email == recipient,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if user is None:
            db.rollback()
            return

        now = datetime.now(UTC)
        raw_token = secrets.token_urlsafe(32)
        token_hash = _hash_reset_token(raw_token)

        reset_token = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=now
            + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
        )

        separator = "&" if "?" in settings.PASSWORD_RESET_URL else "?"

        reset_url = (
            f"{settings.PASSWORD_RESET_URL}{separator}{urlencode({'token': raw_token})}"
        )

        db.add(reset_token)

        # Persist the token before sending its email.
        db.commit()

    except EmailVerificationError:
        db.rollback()

        logger.warning("Could not check SES recipient verification status")
        return

    except SQLAlchemyError:
        db.rollback()

        logger.error("Could not persist password reset token")
        return

    try:
        send_password_reset_email(
            recipient,
            reset_url,
        )

    except EmailDeliveryUncertainError:
        # SES may already have accepted the message.
        # Preserve the token until its normal expiration.
        logger.warning("Password reset email delivery uncertain; reset token retained")
        return

    except EmailDeliveryError:
        # A confirmed delivery failure should invalidate
        # only the newly issued reset token.
        try:
            db.execute(
                update(PasswordResetToken)
                .where(
                    PasswordResetToken.token_hash == token_hash,
                    PasswordResetToken.used_at.is_(None),
                )
                .values(used_at=datetime.now(UTC))
            )

            db.commit()

        except SQLAlchemyError:
            db.rollback()

            logger.error("Could not invalidate reset token after SMTP failure")

        logger.warning("Password reset email delivery unsuccessful")


def process_password_reset_request(
    data: ForgotPasswordRequest,
) -> None:
    """Process a recovery request with an independent database session."""

    try:
        with SessionLocal() as db:
            request_password_reset(db, data)

    except (
        SQLAlchemyError,
        EmailVerificationError,
        EmailDeliveryError,
        EmailDeliveryUncertainError,
    ) as exc:
        logger.error(
            "Background password reset processing failed: %s",
            type(exc).__name__,
        )


def reset_password(db: Session, data: ResetPasswordRequest) -> None:
    """Atomically consume a reset token and update the password."""

    token_hash = _hash_reset_token(data.token)

    try:
        user_id = db.scalar(
            select(PasswordResetToken.user_id).where(
                PasswordResetToken.token_hash == token_hash,
            )
        )

        if user_id is None:
            raise InvalidPasswordResetTokenError()

        # Serialize password resets and token issuance for this user.
        user = db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if user is None or user.status != UserStatus.ACTIVE:
            raise InvalidPasswordResetTokenError()

        now = datetime.now(UTC)

        result = db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
            .values(used_at=now)
            .returning(PasswordResetToken.user_id)
        )

        if result.scalar_one_or_none() is None:
            raise InvalidPasswordResetTokenError()

        # Reuse the existing Argon2 password hashing implementation.
        user.password_hash = hash_password(data.new_password)

        # Invalidate refresh tokens issued before this reset.
        user.token_version += 1

        # Revoke all outstanding refresh sessions.
        db.execute(
            update(RefreshSession)
            .where(
                RefreshSession.user_id == user.id,
                RefreshSession.revoked_at.is_(None),
                RefreshSession.used_at.is_(None),
            )
            .values(revoked_at=now)
        )

        # Invalidate every other outstanding reset token.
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
