import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pika
import pytest
from app.worker import (
    get_pending_event,
    publish_event,
    publish_pending_event,
    run_worker,
    stop_worker,
)
from sqlalchemy.dialects import postgresql


@pytest.fixture
def outbox_event():
    event_id = uuid4()

    envelope = {
        "event_id": str(event_id),
        "type": "user.registered",
        "version": 1,
        "occurred_at": "2026-11-20T10:00:00Z",
        "payload": {
            "user_id": str(uuid4()),
            "username": "testuser",
        },
        "meta": {"request_id": "test-request"},
    }

    return SimpleNamespace(
        id=uuid4(),
        event_id=event_id,
        type="user.registered",
        payload=envelope,
        published_at=None,
    )


def test_select_pending_events_uses_row_locking():
    session = MagicMock()
    session.scalar.return_value = None

    result = get_pending_event(session)

    assert result is None

    statement = session.scalar.call_args.args[0]

    sql = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )

    assert "published_at IS NULL" in sql
    assert "FOR UPDATE SKIP LOCKED" in sql
    assert "LIMIT 1" in sql


def test_publish_preserves_original_envelope(outbox_event):
    channel = MagicMock()
    channel.basic_publish.return_value = True

    original = json.loads(json.dumps(outbox_event.payload))

    publish_event(channel, outbox_event)

    kwargs = channel.basic_publish.call_args.kwargs

    assert kwargs["exchange"] == "tracker.events"
    assert kwargs["routing_key"] == "user.registered"
    assert json.loads(kwargs["body"]) == original

    properties = kwargs["properties"]

    assert properties.delivery_mode == 2
    assert properties.content_type == "application/json"
    assert properties.message_id == str(outbox_event.event_id)
    assert kwargs["mandatory"] is True


def test_publish_rejects_unconfirmed_event(outbox_event):
    channel = MagicMock()
    channel.basic_publish.side_effect = (
        pika.exceptions.NackError([])
    )

    with pytest.raises(pika.exceptions.NackError):
        publish_event(channel, outbox_event)


def test_publish_accepts_confirmed_event(outbox_event):
    channel = MagicMock()
    channel.basic_publish.return_value = None

    publish_event(channel, outbox_event)

    channel.basic_publish.assert_called_once()
    

def test_publish_propagates_rabbitmq_failure(outbox_event):
    channel = MagicMock()
    channel.basic_publish.side_effect = (
        pika.exceptions.AMQPConnectionError("Connection lost")
    )

    with pytest.raises(pika.exceptions.AMQPConnectionError):
        publish_event(channel, outbox_event)


def test_publish_rejects_mismatched_event_id(outbox_event):
    outbox_event.payload["event_id"] = str(uuid4())
    channel = MagicMock()

    with pytest.raises(ValueError, match="metadata mismatch"):
        publish_event(channel, outbox_event)

    channel.basic_publish.assert_not_called()


def test_publish_marks_confirmed_event(outbox_event):
    session = MagicMock()
    session.scalar.return_value = outbox_event

    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with (
        patch("app.worker.SessionLocal", session_factory),
        patch("app.worker.publish_event") as publisher,
    ):
        result = publish_pending_event(MagicMock())

    assert result is True
    publisher.assert_called_once()
    assert isinstance(outbox_event.published_at, datetime)
    assert outbox_event.published_at.tzinfo is not None

    session.commit.assert_called_once()


def test_failed_publication_does_not_commit(outbox_event):
    session = MagicMock()
    session.scalar.return_value = outbox_event

    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with (
        patch("app.worker.SessionLocal", session_factory),
        patch(
            "app.worker.publish_event",
            side_effect=RuntimeError("Not confirmed"),
        ),
        pytest.raises(RuntimeError, match="Not confirmed"),
    ):
        publish_pending_event(MagicMock())

    assert outbox_event.published_at is None

    session.rollback.assert_called_once()
    session.commit.assert_not_called()


def test_database_commit_failure_is_rolled_back(outbox_event):
    session = MagicMock()
    session.scalar.return_value = outbox_event
    session.commit.side_effect = RuntimeError("Database failure")

    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with (
        patch("app.worker.SessionLocal", session_factory),
        patch("app.worker.publish_event"),
        pytest.raises(RuntimeError, match="Database failure"),
    ):
        publish_pending_event(MagicMock())

    session.rollback.assert_called_once()


def test_no_pending_events_does_not_publish():
    session = MagicMock()
    session.scalar.return_value = None

    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with (
        patch("app.worker.SessionLocal", session_factory),
        patch("app.worker.publish_event") as publisher,
    ):
        result = publish_pending_event(MagicMock())

    assert result is False
    publisher.assert_not_called()
    session.commit.assert_not_called()



def test_failed_publication_logs_event_details(
    outbox_event,
    caplog,
):
    session = MagicMock()
    session.scalar.return_value = outbox_event

    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with (
        patch("app.worker.SessionLocal", session_factory),
        patch(
            "app.worker.publish_event",
            side_effect=RuntimeError("Broker unavailable"),
        ),
        pytest.raises(RuntimeError, match="Broker unavailable"),
        caplog.at_level("ERROR", logger="app.worker"),
    ):
        publish_pending_event(MagicMock())

    assert str(outbox_event.event_id) in caplog.text
    assert outbox_event.type in caplog.text
    assert outbox_event.published_at is None

    session.rollback.assert_called_once()
    session.commit.assert_not_called()


def test_failed_event_can_be_retried(outbox_event):
    session = MagicMock()
    session.scalar.return_value = outbox_event

    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    channel = MagicMock()
    channel.basic_publish.side_effect = [
        pika.exceptions.AMQPConnectionError(
            "Temporary connection failure"
        ),
        None,
    ]

    with patch("app.worker.SessionLocal", session_factory):
        with pytest.raises(pika.exceptions.AMQPConnectionError):
            publish_pending_event(channel)

        assert outbox_event.published_at is None

        result = publish_pending_event(channel)

    assert result is True
    assert channel.basic_publish.call_count == 2
    assert session.commit.call_count == 1
    assert isinstance(outbox_event.published_at, datetime)


def test_unconfirmed_event_can_be_retried(outbox_event):
    session = MagicMock()
    session.scalar.return_value = outbox_event

    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    channel = MagicMock()
    channel.basic_publish.side_effect = [
        pika.exceptions.NackError([]),
        None,
    ]

    with patch("app.worker.SessionLocal", session_factory):
        with pytest.raises(pika.exceptions.NackError):
            publish_pending_event(channel)

        assert outbox_event.published_at is None

        result = publish_pending_event(channel)

    assert result is True
    assert channel.basic_publish.call_count == 2
    assert session.commit.call_count == 1


def test_successful_publication_logs_event_details(
    outbox_event,
    caplog,
):
    session = MagicMock()
    session.scalar.return_value = outbox_event

    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with (
        patch("app.worker.SessionLocal", session_factory),
        patch("app.worker.publish_event"),
        caplog.at_level("INFO", logger="app.worker"),
    ):
        result = publish_pending_event(MagicMock())

    assert result is True
    assert str(outbox_event.event_id) in caplog.text
    assert outbox_event.type in caplog.text
    session.commit.assert_called_once()



def test_worker_reconnects_after_rabbitmq_failure():
    connection = MagicMock()
    connection.is_open = True

    channel = connection.channel.return_value

    attempts = [
        pika.exceptions.AMQPConnectionError(
            "Temporary connection failure"
        ),
        connection,
    ]

    def stop_after_processing(_channel):
        stop_worker()
        return True

    with (
        patch("app.worker.running", True),
        patch("app.worker.create_connection", side_effect=attempts)
        as connect,
        patch(
            "app.worker.publish_pending_event",
            side_effect=stop_after_processing,
        ) as publisher,
        patch("app.worker.time.sleep"),
    ):
        run_worker()

    assert connect.call_count == 2
    publisher.assert_called_once_with(channel)
    channel.confirm_delivery.assert_called_once()
    connection.close.assert_called_once()


def test_worker_shuts_down_gracefully():
    connection = MagicMock()
    connection.is_open = True

    def stop_after_processing(_channel):
        stop_worker()
        return True

    with (
        patch("app.worker.running", True),
        patch(
            "app.worker.create_connection",
            return_value=connection,
        ),
        patch(
            "app.worker.publish_pending_event",
            side_effect=stop_after_processing,
        ),
    ):
        run_worker()

    connection.close.assert_called_once()
