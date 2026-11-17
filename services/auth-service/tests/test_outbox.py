
import uuid

import pytest

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models.outbox import OutboxEvent
from app.models.user import User
from app.schemas.user import UserRegisterRequest
from app.services.user_service import register_user


def test_registration_creates_outbox_event(client, db_session):
    suffix = uuid.uuid4().hex[:10]
    username = f"outbox{suffix}"
    email = f"{username}@example.com"

    response = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": "Password123",
            "display_name": "Outbox Test",
        },
    )

    assert response.status_code == 201

    user_id = response.json()["id"]

    event = db_session.scalar(
        select(OutboxEvent).where(
            OutboxEvent.type == "user.registered",
            OutboxEvent.payload["payload"]["username"].as_string() == username,
        )
    )

    assert event is not None
    assert event.event_id is not None
    assert event.created_at is not None
    assert event.published_at is None

    assert event.payload["type"] == "user.registered"
    assert event.payload["version"] == 1
    assert event.payload["payload"]["user_id"] == user_id

    assert event.payload["payload"]["username"] == username
    assert event.payload["payload"]["email"] == email
    assert event.payload["payload"]["display_name"] == "Outbox Test"

    assert event.payload["event_id"] == str(event.event_id)
    assert event.payload["occurred_at"]
    assert event.payload["meta"]["request_id"] is None


def test_outbox_event_id_is_unique(db_session):
    event_id = uuid.uuid4()

    first_event = OutboxEvent(
        event_id=event_id,
        type="user.registered",
        payload={"type": "user.registered"},
    )

    second_event = OutboxEvent(
        event_id=event_id,
        type="user.registered",
        payload={"type": "user.registered"},
    )

    db_session.add(first_event)
    db_session.flush()

    db_session.add(second_event)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


def test_user_insert_rolls_back_when_outbox_insert_fails(
    db_session,
    monkeypatch,
):
    initial_count = db_session.scalar(
        select(func.count()).select_from(OutboxEvent)
    )

    existing_event_id = uuid.uuid4()

    existing_event = OutboxEvent(
        event_id=existing_event_id,
        type="user.registered",
        payload={"type": "user.registered"},
    )

    db_session.add(existing_event)
    db_session.commit()

    monkeypatch.setattr(
        "app.services.user_service.uuid.uuid4",
        lambda: existing_event_id,
    )

    suffix = uuid.uuid4().hex[:10]
    username = f"rollback{suffix}"
    email = f"{username}@example.com"

    data = UserRegisterRequest(
        username=username,
        email=email,
        password="Password123",
        display_name="Rollback Test",
    )

    with pytest.raises(IntegrityError):
        register_user(db_session, data)

    user = db_session.scalar(
        select(User).where(User.username == username)
    )

    assert user is None

    event_count = db_session.scalar(
        select(func.count()).select_from(OutboxEvent)
    )

    assert event_count == initial_count + 1
