"""Amazon SES email delivery service."""

import logging

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmailDeliveryError(Exception):
    """Raised when an email cannot be delivered."""


def send_password_reset_email(
    recipient: str,
    reset_url: str,
) -> None:
    """Send a password reset email using Amazon SES."""

    settings = get_settings()

    try:
        ses_client = boto3.client(
            "sesv2",
            region_name=settings.SES_REGION,
        )

        ses_client.send_email(
            FromEmailAddress=settings.SMTP_FROM_EMAIL,
            Destination={
                "ToAddresses": [recipient],
            },
            Content={
                "Simple": {
                    "Subject": {
                        "Data": "Reset your IssueTracker password",
                        "Charset": "UTF-8",
                    },
                    "Body": {
                        "Text": {
                            "Data": (
                                f"Hello,\n\n"
                                "We received a request to reset your "
                                "IssueTracker password.\n\n"
                                "Use the link below to choose a new password:\n\n"
                                f"{reset_url}\n\n"
                                "This link expires in "
                                f"{settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} "
                                "minutes.\n\n"
                                "If you did not request a password reset, "
                                "you can ignore this email.\n\n"
                                "Regards,\n"
                                "IssueTracker Team"
                            ),
                            "Charset": "UTF-8",
                        },
                    },
                },
            },
        )

    except (ClientError, BotoCoreError, ValueError) as exc:
        logger.exception("Amazon SES password reset email delivery failed")
        raise EmailDeliveryError("Unable to deliver the password reset email.") from exc
