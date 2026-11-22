import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pika
import pytest
from app import worker
from common.events import build_event
from sqlalchemy.dialects import postgresql


def make_outbox_event(event_type="issue.created"):
    envelope_model = build_event(
        type=event_type,
        payload={"issue_id": str(uuid4())},
        request_id="relay-test-request",
    )
    envelope = envelope_model.model_dump(mode="json")
    return SimpleNamespace(
        id=uuid4(),
        event_id=envelope_model.event_id,
        type=event_type,
        payload=envelope,
        published_at=None,
    )


def test_pending_event_selection_uses_skip_locked():
    session = MagicMock()
    worker.get_pending_event(session)

    statement = session.scalar.call_args.args[0]
    compiled = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "published_at IS NULL" in compiled
    assert "FOR UPDATE SKIP LOCKED" in compiled
    assert "LIMIT 1" in compiled


def test_publish_event_sends_original_persistent_envelope():
    event = make_outbox_event("issue.updated")
    channel = MagicMock()
    original = json.loads(json.dumps(event.payload))

    worker.publish_event(channel, event)

    publish_args = channel.basic_publish.call_args.kwargs
    assert publish_args["exchange"] == "tracker.events"
    assert publish_args["routing_key"] == "issue.updated"
    assert json.loads(publish_args["body"]) == original
    assert publish_args["mandatory"] is True
    assert publish_args["properties"].content_type == "application/json"
    assert publish_args["properties"].delivery_mode == 2
    assert publish_args["properties"].message_id == str(event.event_id)


def test_publish_event_rejects_event_metadata_mismatch():
    event = make_outbox_event()
    event.payload["type"] = "issue.deleted"
    channel = MagicMock()

    with pytest.raises(ValueError, match="metadata mismatch"):
        worker.publish_event(channel, event)

    channel.basic_publish.assert_not_called()


def test_publish_pending_event_marks_confirmed_event_published():
    event = make_outbox_event()
    session = MagicMock()
    session.scalar.return_value = event
    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with (
        patch.object(worker, "SessionLocal", session_factory),
        patch.object(worker, "publish_event") as publish,
    ):
        result = worker.publish_pending_event(MagicMock())

    assert result is True
    publish.assert_called_once()
    assert isinstance(event.published_at, datetime)
    assert event.published_at.tzinfo is not None
    session.commit.assert_called_once()
    session.rollback.assert_not_called()


def test_publish_pending_event_leaves_failed_event_unpublished():
    event = make_outbox_event()
    session = MagicMock()
    session.scalar.return_value = event
    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with (
        patch.object(worker, "SessionLocal", session_factory),
        patch.object(
            worker,
            "publish_event",
            side_effect=pika.exceptions.AMQPConnectionError("disconnected"),
        ),
        pytest.raises(pika.exceptions.AMQPConnectionError),
    ):
        worker.publish_pending_event(MagicMock())

    assert event.published_at is None
    session.rollback.assert_called_once()
    session.commit.assert_not_called()


def test_publish_pending_event_returns_false_when_queue_is_empty():
    session = MagicMock()
    session.scalar.return_value = None
    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with (
        patch.object(worker, "SessionLocal", session_factory),
        patch.object(worker, "publish_event") as publish,
    ):
        result = worker.publish_pending_event(MagicMock())

    assert result is False
    publish.assert_not_called()
    session.rollback.assert_called_once()
    session.commit.assert_not_called()


def test_publish_pending_event_requires_database_configuration(monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", None)

    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        worker.publish_pending_event(MagicMock())
