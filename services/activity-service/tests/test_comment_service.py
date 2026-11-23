import json
from datetime import UTC
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest
from app.services import comment_service
from app.services.comment_service import (
    CommentNotFoundError,
    CommentNotOwnedError,
    create_comment,
    delete_comment,
    update_comment,
)
from jsonschema import Draft202012Validator, FormatChecker

COMMENT_ID = UUID("22222222-2222-4222-8222-222222222222")


def test_create_comment_persists_author_and_body():
    session = MagicMock()
    issue_id = uuid4()
    actor_id = uuid4()

    entry = create_comment(
        session,
        issue_id=issue_id,
        actor_id=actor_id,
        body="**Markdown** comment",
    )

    session.add.assert_called_once_with(entry)
    session.commit.assert_called_once()
    session.refresh.assert_called_once_with(entry)
    assert entry.entry_type == "comment"
    assert entry.issue_id == issue_id
    assert entry.actor_id == actor_id
    assert entry.body == "**Markdown** comment"
    assert entry.data == {"mentioned_user_ids": []}


def test_update_comment_only_allows_author_and_sets_edited_time():
    actor_id = uuid4()
    entry = SimpleNamespace(
        actor_id=actor_id,
        entry_type="comment",
        deleted_at=None,
        body="before",
        edited_at=None,
    )
    session = MagicMock()
    session.scalar.return_value = entry

    updated = update_comment(
        session,
        comment_id=uuid4(),
        actor_id=actor_id,
        body="after",
    )

    assert updated.body == "after"
    assert updated.edited_at.tzinfo == UTC
    session.commit.assert_called_once()


def test_update_comment_forbids_other_author():
    entry = SimpleNamespace(actor_id=uuid4(), deleted_at=None)
    session = MagicMock()
    session.scalar.return_value = entry

    with pytest.raises(CommentNotOwnedError):
        update_comment(
            session,
            comment_id=uuid4(),
            actor_id=uuid4(),
            body="unauthorized edit",
        )

    session.commit.assert_not_called()


def test_delete_comment_soft_deletes_and_forbids_other_author():
    actor_id = uuid4()
    entry = SimpleNamespace(actor_id=actor_id, deleted_at=None)
    session = MagicMock()
    session.scalar.return_value = entry

    delete_comment(session, comment_id=uuid4(), actor_id=actor_id)

    assert entry.deleted_at is not None
    session.commit.assert_called_once()

    session.scalar.return_value = SimpleNamespace(actor_id=uuid4(), deleted_at=None)
    session.reset_mock()
    with pytest.raises(CommentNotOwnedError):
        delete_comment(session, comment_id=uuid4(), actor_id=uuid4())
    session.commit.assert_not_called()


def test_update_missing_comment_raises_not_found():
    session = MagicMock()
    session.scalar.return_value = None

    with pytest.raises(CommentNotFoundError):
        update_comment(
            session,
            comment_id=uuid4(),
            actor_id=uuid4(),
            body="body",
        )


def test_publish_comment_added_publishes_event():
    project_member_id = uuid4()
    comment = SimpleNamespace(
        id=COMMENT_ID,
        issue_id=uuid4(),
        actor_id=uuid4(),
        body="A comment",
        data={"mentioned_user_ids": ["33333333-3333-4333-8333-333333333333"]},
    )
    connection = MagicMock()
    channel = connection.channel.return_value

    with (
        patch.dict("os.environ", {"RABBITMQ_URL": "amqp://guest:guest@localhost/"}),
        patch.object(
            comment_service.pika,
            "BlockingConnection",
            return_value=connection,
        ),
    ):
        comment_service.publish_comment_added(comment, "TEST-1", [str(project_member_id)])

    channel.exchange_declare.assert_called_once_with(
        exchange="tracker.events",
        exchange_type="topic",
        durable=True,
    )
    channel.basic_publish.assert_called_once()

    args = channel.basic_publish.call_args.kwargs
    assert args["exchange"] == "tracker.events"
    assert args["routing_key"] == "comment.added"
    assert args["mandatory"] is True
    assert connection.close.called
    channel.confirm_delivery.assert_called_once_with()
    event = json.loads(args["body"])
    contract_path = Path(__file__).resolve().parents[3] / "contracts/events/comment.added.v1.json"
    validator = Draft202012Validator(
        json.loads(contract_path.read_text(encoding="utf-8")),
        format_checker=FormatChecker(),
    )
    validator.validate(event)
    assert event["payload"] == {
        "author_id": str(comment.actor_id),
        "issue_id": str(comment.issue_id),
        "comment_id": str(comment.id),
        "key": "TEST-1",
        "body": comment.body,
        "mentioned_user_ids": comment.data["mentioned_user_ids"],
        "project_member_ids": [str(project_member_id)],
    }
    assert args["properties"].message_id == event["event_id"]
    for required in ("author_id", "key"):
        invalid = {**event, "payload": event["payload"].copy()}
        del invalid["payload"][required]
        assert not validator.is_valid(invalid)


def test_publish_comment_added_best_effort_swallows_failure():
    comment = SimpleNamespace(id=COMMENT_ID)

    with patch.object(
        comment_service,
        "publish_comment_added",
        side_effect=RuntimeError("RabbitMQ unavailable"),
    ):
        comment_service.publish_comment_added_best_effort(comment, "TEST-1")
