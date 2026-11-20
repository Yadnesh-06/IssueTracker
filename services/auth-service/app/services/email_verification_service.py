"""Amazon SES email identity verification service."""

from functools import lru_cache

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings


class EmailVerificationError(Exception):
    """Raised when an SES email verification operation fails."""


@lru_cache
def get_ses_client():
    """Create and reuse an SES v2 client using the AWS credential provider chain."""
    settings = get_settings()

    return boto3.client(
        "sesv2",
        region_name=settings.SES_REGION,
    )


def request_email_verification(email: str) -> str:
    """Request SES verification for an email identity.

    If the identity already exists, retrieve its current verification status
    instead of attempting to create it again.

    Returns the SES VerificationStatus, such as SUCCESS or PENDING.
    """
    client = get_ses_client()

    try:
        try:
            client.create_email_identity(
                EmailIdentity=email,
            )
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code")

            if error_code not in {
                "AlreadyExistsException",
                "ConflictException",
            }:
                raise

        response = client.get_email_identity(
            EmailIdentity=email,
        )

        return response.get("VerificationStatus", "NOT_STARTED")

    except (ClientError, BotoCoreError) as exc:
        raise EmailVerificationError(
            "Failed to request SES email identity verification"
        ) from exc


def get_email_verification_status(email: str) -> str:
    """Retrieve the current SES verification status for an email identity."""
    try:
        response = get_ses_client().get_email_identity(
            EmailIdentity=email,
        )

        return response.get("VerificationStatus", "NOT_STARTED")

    except (ClientError, BotoCoreError) as exc:
        raise EmailVerificationError(
            "Failed to retrieve SES email verification status"
        ) from exc


def is_email_verified(email: str) -> bool:
    """Return True only when SES reports successful identity verification."""
    return get_email_verification_status(email) == "SUCCESS"
