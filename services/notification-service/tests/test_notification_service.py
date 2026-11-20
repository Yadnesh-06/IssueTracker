from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.services import notification_service
from fastapi import HTTPException


def test_list_notifications_uses_authenticated_user(monkeypatch):
    session = MagicMock()
    user_id = uuid4()
    expected = [MagicMock()]

    def fake_list(session, recipient_id, limit):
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
    )

    assert result == expected


def test_unread_count_uses_authenticated_user(monkeypatch):
    session = MagicMock()
    user_id = uuid4()

    def fake_count(session, recipient_id):
        assert recipient_id == user_id
        return 3

    monkeypatch.setattr(
        notification_service.notification_repository,
        "count_unread_notifications",
        fake_count,
    )

    assert notification_service.get_unread_count(
        session,
        user_id,
    ) == 3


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
        )

    assert exc.value.status_code == 404
    session.commit.assert_not_called()


def test_mark_unread_notification_as_read(monkeypatch):
    session = MagicMock()

    notification = MagicMock()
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
    )

    assert notification.read_at is not None
    assert notification.read_at.tzinfo is not None
    session.commit.assert_called_once()


def test_already_read_notification_is_noop(monkeypatch):
    session = MagicMock()

    original_read_at = datetime.now(UTC)

    notification = MagicMock()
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
    )

    assert notification.read_at == original_read_at
    session.commit.assert_not_called()
