"""Amazon SES sandbox recipient identity verification service."""

from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings


class EmailVerificationError(Exception):
    """Raised when an SES identity verification operation fails."""


def get_ses_session():
    """Use dedicated SES credentials without changing the S3 credential source."""
    settings = get_settings()
    access_key = settings.SES_API_ACCESS_KEY_ID
    secret_key = settings.SES_API_SECRET_ACCESS_KEY

    if bool(access_key) != bool(secret_key):
        raise EmailVerificationError(
            "Both SES API access key settings must be configured."
        )

    if access_key and secret_key:
        return boto3.Session(
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
        )

    return boto3.Session(profile_name=settings.SES_AWS_PROFILE)


@lru_cache
def get_ses_client():
    """Create and reuse an SES v2 client."""

    settings = get_settings()
    session = get_ses_session()
    return session.client(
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


@lru_cache
def get_ses_legacy_client():
    """Create an SES client used to resend pending verification emails."""
    settings = get_settings()
    session = get_ses_session()
    return session.client(
        "ses",
        region_name=settings.SES_REGION,
        config=Config(
            connect_timeout=3,
            read_timeout=5,
            retries={"mode": "standard", "total_max_attempts": 2},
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

    if current_status in {"PENDING", "FAILED", "TEMPORARY_FAILURE"}:
        try:
            get_ses_legacy_client().verify_email_identity(EmailAddress=email)
        except (ClientError, BotoCoreError) as exc:
            raise EmailVerificationError(
                "Failed to resend the SES recipient verification email."
            ) from exc
        return "PENDING"

    if current_status == "SUCCESS":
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
