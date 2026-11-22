import base64
from datetime import UTC, datetime
from uuid import UUID

import pytest
from app.services.activity_query_service import decode_cursor, encode_cursor


def test_cursor_round_trip():
    created_at = datetime(2026, 11, 21, 5, 0, tzinfo=UTC)
    entry_id = UUID("8d3e7b5a-2f3d-4c6a-9b1e-123456789abc")

    cursor = encode_cursor(created_at, entry_id)

    decoded_at, decoded_id = decode_cursor(cursor)

    assert decoded_at == created_at
    assert decoded_id == entry_id


@pytest.mark.parametrize(
    "cursor",
    [
        "",
        "not-base64",
        base64.urlsafe_b64encode(b"invalid-payload").decode(),
        base64.urlsafe_b64encode(
            b"2026-11-21T05:00:00|8d3e7b5a-2f3d-4c6a-9b1e-123456789abc"
        ).decode(),
        base64.urlsafe_b64encode(
            b"2026-11-21T05:00:00Z|not-a-uuid"
        ).decode(),
    ],
)
def test_invalid_cursor_raises_value_error(cursor):
    with pytest.raises(ValueError, match="Invalid activity cursor"):
        decode_cursor(cursor)
