from io import BytesIO

from PIL import Image, UnidentifiedImageError

MAX_PROFILE_PICTURE_SIZE = 2 * 1024 * 1024

ALLOWED_IMAGE_FORMATS = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
}


class InvalidProfilePictureError(Exception):
    """Raised when a profile picture fails validation."""


def validate_profile_picture(file_content: bytes) -> str:
    """
    Validate image size and actual image format.

    Returns the verified MIME content type.
    """
    if not file_content:
        raise InvalidProfilePictureError("Profile picture cannot be empty")

    if len(file_content) > MAX_PROFILE_PICTURE_SIZE:
        raise InvalidProfilePictureError(
            "Profile picture must not exceed 2 MB"
        )

    try:
        with Image.open(BytesIO(file_content)) as image:
            image_format = image.format

            if image_format not in ALLOWED_IMAGE_FORMATS:
                raise InvalidProfilePictureError(
                    "Only JPG and PNG images are allowed"
                )

            image.verify()

        return ALLOWED_IMAGE_FORMATS[image_format]

    except InvalidProfilePictureError:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise InvalidProfilePictureError(
            "Uploaded file is not a valid image"
        ) from exc
