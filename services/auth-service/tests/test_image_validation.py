from io import BytesIO

import pytest
from PIL import Image

from app.services.image_validation import (
    MAX_PROFILE_PICTURE_SIZE,
    InvalidProfilePictureError,
    validate_profile_picture,
)


def create_image(image_format: str) -> bytes:
    buffer = BytesIO()

    image = Image.new("RGB", (10, 10), color="red")
    image.save(buffer, format=image_format)

    return buffer.getvalue()


def test_valid_jpeg_is_accepted():
    content = create_image("JPEG")

    result = validate_profile_picture(content)

    assert result == "image/jpeg"


def test_valid_png_is_accepted():
    content = create_image("PNG")

    result = validate_profile_picture(content)

    assert result == "image/png"


def test_invalid_file_content_is_rejected():
    with pytest.raises(InvalidProfilePictureError):
        validate_profile_picture(b"not an image")


def test_empty_file_is_rejected():
    with pytest.raises(InvalidProfilePictureError):
        validate_profile_picture(b"")


def test_file_larger_than_2mb_is_rejected():
    content = b"x" * (MAX_PROFILE_PICTURE_SIZE + 1)

    with pytest.raises(
        InvalidProfilePictureError,
        match="must not exceed 2 MB",
    ):
        validate_profile_picture(content)
