from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings


class StorageConfigurationError(Exception):
    """Raised when S3 configuration is missing or invalid."""


class StorageOperationError(Exception):
    """Raised when an S3 operation fails."""


@lru_cache
def get_s3_client():
    """Create and reuse an S3 client using the AWS credential provider chain."""
    settings = get_settings()

    return boto3.client(
        "s3",
        region_name=settings.S3_REGION,
        config=Config(signature_version="s3v4"),
    )


def get_bucket_name() -> str:
    """Return the configured S3 bucket name."""
    bucket_name = get_settings().S3_BUCKET_NAME

    if not bucket_name:
        raise StorageConfigurationError(
            "S3_BUCKET_NAME is not configured"
        )

    return bucket_name


def upload_profile_picture(
    object_key: str,
    file_content: bytes,
    content_type: str,
) -> None:
    """Upload a profile picture to the private S3 bucket."""
    try:
        get_s3_client().put_object(
            Bucket=get_bucket_name(),
            Key=object_key,
            Body=file_content,
            ContentType=content_type,
        )
    except (ClientError, BotoCoreError) as exc:
        raise StorageOperationError(
            "Failed to upload profile picture"
        ) from exc


def generate_profile_picture_url(object_key: str) -> str:
    """Generate a temporary URL for accessing a private profile picture."""
    settings = get_settings()

    try:
        return get_s3_client().generate_presigned_url(
            "get_object",
            Params={
                "Bucket": get_bucket_name(),
                "Key": object_key,
            },
            ExpiresIn=settings.S3_PRESIGNED_URL_EXPIRE_SECONDS,
        )
    except (ClientError, BotoCoreError) as exc:
        raise StorageOperationError(
            "Failed to generate profile picture URL"
        ) from exc


def delete_profile_picture(object_key: str) -> None:
    """Delete a profile picture from the private S3 bucket."""
    try:
        get_s3_client().delete_object(
            Bucket=get_bucket_name(),
            Key=object_key,
        )
    except (ClientError, BotoCoreError) as exc:
        raise StorageOperationError(
            "Failed to delete profile picture"
        ) from exc
