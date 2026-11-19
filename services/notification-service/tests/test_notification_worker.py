
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from app import worker
from common.events import build_event


@pytest.fixture
def worker_context(monkeypatch):
    """Replace the database and event handlers with mocks."""

    channel = MagicMock()
    method = SimpleNamespace(delivery_tag=123)

    session = MagicMock()
    session_manager = MagicMock()
    session_manager.__enter__.return_value = session
    session_manager.__exit__.return_value = False

    session_factory = MagicMock(return_value=session_manager)
    watcher_handler = MagicMock()
    recipient_handler = MagicMock()

    monkeypatch.setattr(worker, "engine", object())
    monkeypatch.setattr(worker, "Session", session_factory)
    monkeypatch.setattr(
        worker, "handle_watcher_event", watcher_handler
    )
    monkeypatch.setattr(
        worker, "handle_recipient_event", recipient_handler
    )
    monkeypatch.setattr(worker.time, "sleep", lambda _: None)

    return SimpleNamespace(
        channel=channel,
        method=method,
        session=session,
        session_factory=session_factory,
        watcher_handler=watcher_handler,
        recipient_handler=recipient_handler,
    )


def send_event(context, event_type):
    event = build_event(
        type=event_type,
        payload={"user_id": "test-user"},
    )

    worker.process_message(
        context.channel,
        context.method,
        None,
        event.model_dump_json().encode(),
    )

    return event


@pytest.mark.parametrize(
    "event_type",
    [
        "user.registered",
        "user.updated",
        "user.deleted",
    ],
)
def test_user_events_route_to_recipient_handler(
    worker_context,
    event_type,
):
    context = worker_context

    send_event(context, event_type)

    context.recipient_handler.assert_called_once()
    context.watcher_handler.assert_not_called()
    context.session.commit.assert_called_once()

    context.channel.basic_ack.assert_called_once_with(
        delivery_tag=123
    )


@pytest.mark.parametrize(
    "event_type",
    ["issue.created", "issue.updated"],
)
def test_issue_events_route_to_watcher_handler(
    worker_context,
    event_type,
):
    context = worker_context

    send_event(context, event_type)

    context.watcher_handler.assert_called_once()
    context.recipient_handler.assert_not_called()
    context.session.commit.assert_called_once()

    context.channel.basic_ack.assert_called_once_with(
        delivery_tag=123
    )


def test_unknown_event_is_acknowledged(worker_context):
    context = worker_context

    send_event(context, "project.created")

    context.recipient_handler.assert_not_called()
    context.watcher_handler.assert_not_called()
    context.session_factory.assert_not_called()

    context.channel.basic_ack.assert_called_once_with(
        delivery_tag=123
    )


def test_invalid_json_is_rejected(worker_context):
    context = worker_context

    worker.process_message(
        context.channel,
        context.method,
        None,
        b"invalid-json",
    )

    context.channel.basic_reject.assert_called_once_with(
        delivery_tag=123,
        requeue=False,
    )

    context.channel.basic_ack.assert_not_called()


def test_invalid_user_event_is_rejected(worker_context):
    context = worker_context

    context.recipient_handler.side_effect = ValueError(
        "Invalid recipient event"
    )

    send_event(context, "user.registered")

    context.channel.basic_reject.assert_called_once_with(
        delivery_tag=123,
        requeue=False,
    )

    context.session.commit.assert_not_called()
    context.channel.basic_ack.assert_not_called()


def test_database_failure_requeues_event(worker_context):
    context = worker_context

    context.session.commit.side_effect = RuntimeError(
        "Database unavailable"
    )

    send_event(context, "user.registered")

    context.channel.basic_nack.assert_called_once_with(
        delivery_tag=123,
        requeue=True,
    )

    context.channel.basic_ack.assert_not_called()


def test_ack_occurs_after_commit(worker_context):
    context = worker_context
    actions = []

    context.session.commit.side_effect = (
        lambda: actions.append("commit")
    )

    context.channel.basic_ack.side_effect = (
        lambda **kwargs: actions.append("ack")
    )

    send_event(context, "user.registered")

    assert actions == ["commit", "ack"]


def test_no_ack_before_database_commit(worker_context):
    context = worker_context

    def fail_commit():
        context.channel.basic_ack.assert_not_called()
        raise RuntimeError("Commit failed")

    context.session.commit.side_effect = fail_commit

    send_event(context, "user.updated")

    context.channel.basic_ack.assert_not_called()
    context.channel.basic_nack.assert_called_once()
