from unittest.mock import MagicMock
from uuid import uuid4

from app.services import notification_recipient_service


def test_watchers_and_mentions_are_combined(monkeypatch):
    session = MagicMock()
    issue_id = uuid4()
    actor_id = uuid4()
    watcher_id = uuid4()
    mentioned_id = uuid4()

    monkeypatch.setattr(
        notification_recipient_service.watcher_repository,
        "get_watchers",
        lambda session, issue_id: [watcher_id],
    )

    session.scalars.return_value.all.return_value = [
        watcher_id,
        mentioned_id,
    ]

    result = (
        notification_recipient_service.select_notification_recipients(
            session=session,
            issue_id=issue_id,
            actor_id=actor_id,
            mentioned_user_ids={mentioned_id},
        )
    )

    assert result == sorted([watcher_id, mentioned_id])


def test_actor_is_excluded_from_candidates(monkeypatch):
    session = MagicMock()
    issue_id = uuid4()
    actor_id = uuid4()
    watcher_id = uuid4()

    monkeypatch.setattr(
        notification_recipient_service.watcher_repository,
        "get_watchers",
        lambda session, issue_id: [actor_id, watcher_id],
    )

    session.scalars.return_value.all.return_value = [watcher_id]

    result = (
        notification_recipient_service.select_notification_recipients(
            session=session,
            issue_id=issue_id,
            actor_id=actor_id,
            mentioned_user_ids={actor_id},
        )
    )

    assert result == [watcher_id]


def test_empty_recipients_skip_database_lookup(monkeypatch):
    session = MagicMock()
    issue_id = uuid4()
    actor_id = uuid4()

    monkeypatch.setattr(
        notification_recipient_service.watcher_repository,
        "get_watchers",
        lambda session, issue_id: [actor_id],
    )

    result = (
        notification_recipient_service.select_notification_recipients(
            session=session,
            issue_id=issue_id,
            actor_id=actor_id,
        )
    )

    assert result == []
    session.scalars.assert_not_called()


def test_explicit_recipients_without_watchers(monkeypatch):
    session = MagicMock()
    issue_id = uuid4()
    actor_id = uuid4()
    mentioned_id = uuid4()

    get_watchers = MagicMock()

    monkeypatch.setattr(
        notification_recipient_service.watcher_repository,
        "get_watchers",
        get_watchers,
    )

    session.scalars.return_value.all.return_value = [mentioned_id]

    result = (
        notification_recipient_service.select_notification_recipients(
            session=session,
            issue_id=issue_id,
            actor_id=actor_id,
            mentioned_user_ids={mentioned_id},
            include_watchers=False,
        )
    )

    assert result == [mentioned_id]
    get_watchers.assert_not_called()