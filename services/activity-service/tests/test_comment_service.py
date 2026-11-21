from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID

from app.services import comment_service

ISSUE_ID = UUID("11111111-1111-4111-8111-111111111111")
COMMENT_ID = UUID("22222222-2222-4222-8222-222222222222")
ACTOR_ID = UUID("33333333-3333-4333-8333-333333333333")


def test_create_comment_persists_timeline_entry():
    session = MagicMock()

    comment = comment_service.create_comment(
        session,
        issue_id=ISSUE_ID,
        actor_id=ACTOR_ID,
        body="**Markdown** comment",
    )

    session.add.assert_called_once()
    session.commit.assert_called_once()
    session.refresh.assert_called_once_with(comment)

    assert comment.issue_id == ISSUE_ID
    assert comment.actor_id == ACTOR_ID
    assert comment.entry_type == "comment"
    assert comment.body == "**Markdown** comment"
    assert comment.data == {}


def test_publish_comment_added_publishes_event():
    comment = SimpleNamespace(
        id=COMMENT_ID,
        issue_id=ISSUE_ID,
        actor_id=ACTOR_ID,
        body="A comment",
    )
    event = SimpleNamespace(
        type="comment.added",
        event_id=UUID("44444444-4444-4444-8444-444444444444"),
        model_dump=lambda **kwargs: {
            "type": "comment.added",
            "event_id": "44444444-4444-4444-8444-444444444444",
        },
    )
    connection = MagicMock()
    channel = connection.channel.return_value

    with (
        patch.dict("os.environ", {"RABBITMQ_URL": "amqp://guest:guest@localhost/"}),
        patch.object(comment_service, "build_event", return_value=event),
        patch.object(
            comment_service.pika,
            "BlockingConnection",
            return_value=connection,
        ),
    ):
        comment_service.publish_comment_added(comment)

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


def test_publish_comment_added_best_effort_swallows_failure():
    comment = SimpleNamespace(id=COMMENT_ID)

    with patch.object(
        comment_service,
        "publish_comment_added",
        side_effect=RuntimeError("RabbitMQ unavailable"),
    ):
        comment_service.publish_comment_added_best_effort(comment)


def test_edit_comment_updates_body_and_timestamp():
    session = MagicMock()
    comment = SimpleNamespace(
        id=COMMENT_ID,
        issue_id=ISSUE_ID,
        actor_id=ACTOR_ID,
        entry_type="comment",
        body="Old comment",
        edited_at=None,
        deleted_at=None,
    )
    session.scalar.return_value = comment

    result = comment_service.edit_comment(
        session, ISSUE_ID, COMMENT_ID, ACTOR_ID, "Updated comment"
    )

    assert result is comment
    assert comment.body == "Updated comment"
    assert comment.edited_at is not None
    session.commit.assert_called_once()


def test_delete_comment_sets_deleted_at():
    session = MagicMock()
    comment = SimpleNamespace(
        id=COMMENT_ID,
        issue_id=ISSUE_ID,
        actor_id=ACTOR_ID,
        entry_type="comment",
        deleted_at=None,
    )
    session.scalar.return_value = comment

    result = comment_service.delete_comment(
        session, ISSUE_ID, COMMENT_ID, ACTOR_ID
    )

    assert result is comment
    assert comment.deleted_at is not None
    session.commit.assert_called_once()


def test_edit_comment_returns_none_for_non_author():
    session = MagicMock()
    session.scalar.return_value = None

    result = comment_service.edit_comment(
        session,
        ISSUE_ID,
        COMMENT_ID,
        UUID("55555555-5555-4555-8555-555555555555"),
        "Unauthorized edit",
    )

    assert result is None
    session.commit.assert_not_called()


def test_delete_comment_returns_none_for_non_author():
    session = MagicMock()
    session.scalar.return_value = None

    result = comment_service.delete_comment(
        session,
        ISSUE_ID,
        COMMENT_ID,
        UUID("55555555-5555-4555-8555-555555555555"),
    )

    assert result is None
    session.commit.assert_not_called()
