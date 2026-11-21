"""Amazon SES SMTP email delivery service."""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmailDeliveryError(Exception):
    """Raised when email submission definitively fails."""


class EmailDeliveryUncertainError(Exception):
    """Raised when SMTP acceptance cannot be determined."""


def send_password_reset_email(recipient: str, reset_url: str) -> None:
    """Send a password reset email using Amazon SES SMTP."""

    settings = get_settings()

    if not all(
        (
            settings.SMTP_HOST,
            settings.SMTP_USERNAME,
            settings.SMTP_PASSWORD,
            settings.SMTP_FROM_EMAIL,
        )
    ):
        raise EmailDeliveryError("SMTP configuration is incomplete.")

    message = EmailMessage()
    message["Subject"] = "Reset your IssueTracker password"
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = recipient

    message.set_content(
        "Hello,\n\n"
        "We received a request to reset your IssueTracker password.\n\n"
        "Use the link below to choose a new password:\n\n"
        f"{reset_url}\n\n"
        "This link expires in "
        f"{settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} "
        "minutes.\n\n"
        "If you did not request a password reset, "
        "you can ignore this email.\n\n"
        "Regards,\n"
        "IssueTracker Team"
    )

    tls_context = ssl.create_default_context()

    accepted = False
    sending_started = False
    definitely_rejected = False

    try:
        if settings.SMTP_USE_STARTTLS:
            connection = smtplib.SMTP(
                host=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                timeout=settings.SMTP_TIMEOUT_SECONDS,
            )
        else:
            connection = smtplib.SMTP_SSL(
                host=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                timeout=settings.SMTP_TIMEOUT_SECONDS,
                context=tls_context,
            )

        with connection as smtp:
            if settings.SMTP_USE_STARTTLS:
                smtp.ehlo()
                smtp.starttls(context=tls_context)
                smtp.ehlo()

            smtp.login(
                settings.SMTP_USERNAME,
                settings.SMTP_PASSWORD,
            )

            sending_started = True

            try:
                refused = smtp.send_message(message)

            except (
                smtplib.SMTPRecipientsRefused,
                smtplib.SMTPSenderRefused,
                smtplib.SMTPDataError,
            ):
                definitely_rejected = True
                raise

            if refused:
                definitely_rejected = True

                raise EmailDeliveryError(
                    "The SMTP recipient was rejected."
                )

            accepted = True

    except (smtplib.SMTPException, OSError, ValueError) as exc:
        if accepted:
            logger.warning(
                "SMTP connection closed unsuccessfully "
                "after email acceptance"
            )
            return

        if sending_started and not definitely_rejected:
            logger.warning(
                "Password reset SMTP delivery outcome is uncertain: %s",
                type(exc).__name__,
            )

            raise EmailDeliveryUncertainError(
                "SMTP email acceptance could not be confirmed."
            ) from exc

        logger.warning(
            "Password reset SMTP delivery failed: %s",
            type(exc).__name__,
        )

        raise EmailDeliveryError(
            "Unable to deliver the password reset email."
        ) from exc
