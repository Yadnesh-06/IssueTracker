import json
from unittest.mock import MagicMock, call, patch

from app import worker


def make_message(event_type="issue.updated", version=1):
    body = {
        "event_id": "8d3e7b5a-2f3d-4c6a-9b1e-123456789abc",
        "type": event_type,
        "version": version,
        "occurred_at": "2026-11-21T05:00:00Z",
        "payload": {},
        "meta": {"request_id": "worker-test"},
    }

    method = MagicMock()
    method.delivery_tag = 123

    return method, json.dumps(body).encode()


def test_successful_event_is_acknowledged():
    method, body = make_message()
    channel = MagicMock()

    with (
        patch.object(worker, "SessionLocal", MagicMock()),
        patch.object(worker, "process_issue_event", return_value=True),
    ):
        worker.process_message(channel, method, None, body)

    channel.basic_ack.assert_called_once_with(delivery_tag=123)
    channel.basic_reject.assert_not_called()


def test_unknown_event_is_acknowledged():
    method, body = make_message("issue.unknown")
    channel = MagicMock()

    with (
        patch.object(worker, "SessionLocal", MagicMock()),
        patch.object(worker, "process_issue_event", return_value=False),
    ):
        worker.process_message(channel, method, None, body)

    channel.basic_ack.assert_called_once_with(delivery_tag=123)
    channel.basic_reject.assert_not_called()


def test_invalid_envelope_is_rejected_without_retry():
    method = MagicMock()
    method.delivery_tag = 123
    channel = MagicMock()

    with (
        patch.object(worker, "SessionLocal") as session_factory,
        patch.object(worker.time, "sleep") as sleep,
    ):
        worker.process_message(channel, method, None, b"not-json")

    channel.basic_reject.assert_called_once_with(
        delivery_tag=123,
        requeue=False,
    )
    channel.basic_ack.assert_not_called()
    session_factory.assert_not_called()
    sleep.assert_not_called()


def test_future_issue_version_is_rejected_without_processing():
    method, body = make_message("issue.created", version=2)
    channel = MagicMock()
    with patch.object(worker, "SessionLocal") as session_factory:
        worker.process_message(channel, method, None, body)
    channel.basic_reject.assert_called_once_with(delivery_tag=123, requeue=False)
    session_factory.assert_not_called()


def test_processing_failure_retries_then_rejects():
    method, body = make_message()
    channel = MagicMock()

    with (
        patch.object(worker, "SessionLocal", MagicMock()),
        patch.object(
            worker,
            "process_issue_event",
            side_effect=RuntimeError("database failure"),
        ) as process_event,
        patch.object(worker.time, "sleep") as sleep,
    ):
        worker.process_message(channel, method, None, body)

    assert process_event.call_count == 4
    assert sleep.call_args_list == [
        call(1),
        call(2),
        call(4),
    ]

    channel.basic_reject.assert_called_once_with(
        delivery_tag=123,
        requeue=False,
    )
    channel.basic_ack.assert_not_called()
