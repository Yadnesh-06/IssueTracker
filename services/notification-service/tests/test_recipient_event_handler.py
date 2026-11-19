import os
from datetime import timedelta
from uuid import uuid4

import pytest
from app.models.recipient import Recipient
from app.repositories.recipient_repository import get_recipient
from app.services.recipient_event_handler import handle_recipient_event
from common.events import build_event
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session


@pytest.fixture
def recipient_context():
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        pytest.skip("DATABASE_URL is not configured")

    engine = create_engine(database_url)
    user_id = uuid4()

    try:
        with Session(engine) as session:
            yield session, user_id
    finally:
        with Session(engine) as cleanup:
            cleanup.execute(
                delete(Recipient).where(Recipient.user_id == user_id)
            )
            cleanup.commit()

        engine.dispose()


def process_event(session, event):
    try:
        handle_recipient_event(session, event)
        session.commit()
    except Exception:
        session.rollback()
        raise


def registration_event(user_id):
    return build_event(
        type="user.registered",
        payload={
            "user_id": str(user_id),
            "email": "original@example.com",
            "display_name": "Original User",
        },
    )


def update_event(user_id, status="active"):
    return build_event(
        type="user.updated",
        payload={
            "user_id": str(user_id),
            "email": "updated@example.com",
            "display_name": "Updated User",
            "status": status,
        },
    )


def deletion_event(user_id):
    return build_event(
        type="user.deleted",
        payload={"user_id": str(user_id)},
    )


def test_registration_creates_recipient(recipient_context):
    session, user_id = recipient_context

    process_event(session, registration_event(user_id))

    recipient = get_recipient(session, user_id)

    assert recipient is not None
    assert recipient.email == "original@example.com"
    assert recipient.display_name == "Original User"
    assert recipient.status == "active"


def test_update_changes_recipient(recipient_context):
    session, user_id = recipient_context

    registered = registration_event(user_id)
    updated = update_event(user_id)
    updated.occurred_at = registered.occurred_at + timedelta(seconds=1)

    process_event(session, registered)
    process_event(session, updated)

    session.expire_all()
    recipient = get_recipient(session, user_id)

    assert recipient.email == "updated@example.com"
    assert recipient.display_name == "Updated User"


def test_disabled_user(recipient_context):
    session, user_id = recipient_context

    process_event(session, update_event(user_id, status="disabled"))

    recipient = get_recipient(session, user_id)

    assert recipient.status == "disabled"


def test_deletion_clears_personal_information(recipient_context):
    session, user_id = recipient_context

    registered = registration_event(user_id)
    deleted = deletion_event(user_id)
    deleted.occurred_at = registered.occurred_at + timedelta(seconds=1)

    process_event(session, registered)
    process_event(session, deleted)

    session.expire_all()
    recipient = get_recipient(session, user_id)

    assert recipient is not None
    assert recipient.status == "deleted"
    assert recipient.email is None
    assert recipient.display_name is None


def test_duplicate_registration_is_idempotent(recipient_context):
    session, user_id = recipient_context

    event = registration_event(user_id)

    process_event(session, event)
    process_event(session, event)

    recipient = get_recipient(session, user_id)

    assert recipient.email == "original@example.com"
    assert recipient.last_event_at == event.occurred_at


def test_older_event_does_not_overwrite_newer(recipient_context):
    session, user_id = recipient_context

    older = registration_event(user_id)
    newer = update_event(user_id)
    newer.occurred_at = older.occurred_at + timedelta(seconds=10)

    process_event(session, newer)
    process_event(session, older)

    session.expire_all()
    recipient = get_recipient(session, user_id)

    assert recipient.email == "updated@example.com"
    assert recipient.display_name == "Updated User"


def test_older_registration_cannot_restore_deleted_user(
    recipient_context,
):
    session, user_id = recipient_context

    registered = registration_event(user_id)
    deleted = deletion_event(user_id)
    deleted.occurred_at = registered.occurred_at + timedelta(seconds=10)

    process_event(session, deleted)
    process_event(session, registered)

    session.expire_all()
    recipient = get_recipient(session, user_id)

    assert recipient.status == "deleted"
    assert recipient.email is None


def test_invalid_status_is_rejected(recipient_context):
    session, user_id = recipient_context

    event = update_event(user_id, status="unknown")

    with pytest.raises(ValueError, match="Invalid user status"):
        process_event(session, event)

    assert get_recipient(session, user_id) is None


def test_newer_registration_cannot_restore_deleted_user(
    recipient_context,
):
    session, user_id = recipient_context

    registered = registration_event(user_id)
    deleted = deletion_event(user_id)

    deleted.occurred_at = (
        registered.occurred_at + timedelta(seconds=10)
    )

    newer_registration = registration_event(user_id)
    newer_registration.occurred_at = (
        deleted.occurred_at + timedelta(seconds=10)
    )

    process_event(session, registered)
    process_event(session, deleted)
    process_event(session, newer_registration)

    session.expire_all()
    recipient = get_recipient(session, user_id)

    assert recipient is not None
    assert recipient.status == "deleted"
    assert recipient.email is None
    assert recipient.display_name is None
    assert recipient.last_event_at == deleted.occurred_at


def test_equal_timestamp_does_not_overwrite_recipient(
    recipient_context,
):
    session, user_id = recipient_context

    registered = registration_event(user_id)
    updated = update_event(user_id)

    # Simulate two different events with the same timestamp.
    updated.occurred_at = registered.occurred_at

    process_event(session, registered)
    process_event(session, updated)

    session.expire_all()
    recipient = get_recipient(session, user_id)

    assert recipient is not None
    assert recipient.email == "original@example.com"
    assert recipient.display_name == "Original User"
    assert recipient.last_event_at == registered.occurred_at
