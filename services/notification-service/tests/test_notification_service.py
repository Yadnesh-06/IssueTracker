from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.services import notification_service
from fastapi import HTTPException

ISSUE_ID = uuid4()


@pytest.fixture(autouse=True)
def issue_access(monkeypatch):
    monkeypatch.setattr(
        notification_service.notification_repository,
        "list_notification_issue_ids",
        lambda *args, **kwargs: [ISSUE_ID],
    )
    monkeypatch.setattr(
        notification_service, "accessible_issues", lambda ids, _: set(ids)
    )


def test_list_notifications_uses_authenticated_user(monkeypatch):
    session = MagicMock()
    user_id = uuid4()
    expected = [MagicMock()]

    def fake_list(session, recipient_id, limit, allowed_issue_ids):
        assert allowed_issue_ids == {ISSUE_ID}
        assert recipient_id == user_id
        assert limit == 50
        return expected

    monkeypatch.setattr(
        notification_service.notification_repository,
        "list_notifications",
        fake_list,
    )

    result = notification_service.list_user_notifications(
        session,
        user_id,
        authorization="Bearer test-token",
    )

    assert result == expected


def test_unread_count_uses_authenticated_user(monkeypatch):
    session = MagicMock()
    user_id = uuid4()

    def fake_count(session, recipient_id, allowed_issue_ids):
        assert allowed_issue_ids == {ISSUE_ID}
        assert recipient_id == user_id
        return 3

    monkeypatch.setattr(
        notification_service.notification_repository,
        "count_unread_notifications",
        fake_count,
    )

    assert (
        notification_service.get_unread_count(
            session,
            user_id,
            authorization="Bearer test-token",
        )
        == 3
    )


def test_cannot_mark_another_users_notification_read(monkeypatch):
    session = MagicMock()

    monkeypatch.setattr(
        notification_service.notification_repository,
        "get_notification_for_recipient",
        lambda *args, **kwargs: None,
    )

    with pytest.raises(HTTPException) as exc:
        notification_service.mark_notification_read(
            session,
            notification_id=uuid4(),
            user_id=uuid4(),
            authorization="Bearer test-token",
        )

    assert exc.value.status_code == 404
    session.commit.assert_not_called()


def test_mark_unread_notification_as_read(monkeypatch):
    session = MagicMock()

    notification = MagicMock(issue_id=ISSUE_ID)
    notification.read_at = None

    monkeypatch.setattr(
        notification_service.notification_repository,
        "get_notification_for_recipient",
        lambda *args, **kwargs: notification,
    )

    notification_service.mark_notification_read(
        session,
        notification_id=uuid4(),
        user_id=uuid4(),
        authorization="Bearer test-token",
    )

    assert notification.read_at is not None
    assert notification.read_at.tzinfo is not None
    session.commit.assert_called_once()


def test_already_read_notification_is_noop(monkeypatch):
    session = MagicMock()

    original_read_at = datetime.now(UTC)

    notification = MagicMock(issue_id=ISSUE_ID)
    notification.read_at = original_read_at

    monkeypatch.setattr(
        notification_service.notification_repository,
        "get_notification_for_recipient",
        lambda *args, **kwargs: notification,
    )

    notification_service.mark_notification_read(
        session,
        notification_id=uuid4(),
        user_id=uuid4(),
        authorization="Bearer test-token",
    )

    assert notification.read_at == original_read_at
    session.commit.assert_not_called()


def test_removed_member_cannot_mark_private_notification_read(monkeypatch):
    session = MagicMock()
    notification = MagicMock(issue_id=ISSUE_ID, read_at=None)
    monkeypatch.setattr(
        notification_service.notification_repository,
        "get_notification_for_recipient",
        lambda *args, **kwargs: notification,
    )
    monkeypatch.setattr(notification_service, "accessible_issues", lambda *args: set())
    with pytest.raises(HTTPException) as exc:
        notification_service.mark_notification_read(
            session, uuid4(), uuid4(), authorization="Bearer test-token"
        )
    assert exc.value.status_code == 404
    session.commit.assert_not_called()
