"""Amazon SES sandbox recipient identity verification service."""

from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings


class EmailVerificationError(Exception):
    """Raised when an SES identity verification operation fails."""


@lru_cache
def get_ses_client():
    """Create and reuse an SES v2 client."""

    settings = get_settings()

    return boto3.client(
        "sesv2",
        region_name=settings.SES_REGION,
        config=Config(
            connect_timeout=3,
            read_timeout=5,
            retries={
                "mode": "standard",
                "total_max_attempts": 2,
            },
        ),
    )


def get_email_verification_status(email: str) -> str:
    """Retrieve the current SES recipient verification status."""

    try:
        response = get_ses_client().get_email_identity(
            EmailIdentity=email,
        )

        return response.get(
            "VerificationStatus",
            "NOT_STARTED",
        )

    except ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code")

        if error_code == "NotFoundException":
            return "NOT_STARTED"

        raise EmailVerificationError(
            "Failed to retrieve SES recipient verification status."
        ) from exc

    except BotoCoreError as exc:
        raise EmailVerificationError(
            "Failed to retrieve SES recipient verification status."
        ) from exc


def request_email_verification(email: str) -> str:
    """Initiate sandbox recipient verification when necessary."""

    current_status = get_email_verification_status(email)

    # Existing identities do not need to be recreated.
    if current_status != "NOT_STARTED":
        return current_status

    try:
        get_ses_client().create_email_identity(
            EmailIdentity=email,
        )

    except ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code")

        # Another request may have created the identity concurrently.
        if error_code not in {
            "AlreadyExistsException",
            "ConflictException",
        }:
            raise EmailVerificationError(
                "Failed to request SES recipient verification."
            ) from exc

    except BotoCoreError as exc:
        raise EmailVerificationError(
            "Failed to request SES recipient verification."
        ) from exc

    return get_email_verification_status(email)


def is_email_verified(email: str) -> bool:
    """Return whether SES has verified the recipient identity."""

    return get_email_verification_status(email) == "SUCCESS"
