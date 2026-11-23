from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app.api import notification_api
from app.database import get_db
from app.main import app
from common.auth import CurrentUser, get_current_user
from fastapi import HTTPException
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def authenticated_client():
    user_id = uuid4()
    session = object()

    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=user_id,
        username="test_user",
    )
    app.dependency_overrides[get_db] = lambda: session

    try:
        with TestClient(app) as test_client:
            test_client.headers["Authorization"] = "Bearer test-token"
            yield test_client, user_id, session
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/notifications"),
        ("get", "/api/notifications/unread-count"),
        ("patch", f"/api/notifications/{uuid4()}/read"),
    ],
)
def test_notification_endpoints_require_authentication(
    client,
    method,
    path,
):
    response = getattr(client, method)(path)

    assert response.status_code == 401


def test_list_notifications_scoped_to_authenticated_user(
    authenticated_client,
    monkeypatch,
):
    client, user_id, session = authenticated_client

    notification_id = uuid4()
    issue_id = uuid4()
    actor_id = uuid4()

    def fake_list(db, user_id: object, limit: int, authorization: str):
        assert authorization == "Bearer test-token"
        assert db is session
        assert user_id == authenticated_client[1]
        assert limit == 50

        return [
            {
                "id": notification_id,
                "recipient_id": user_id,
                "type": "comment",
                "issue_id": issue_id,
                "issue_key": "DEMO-1",
                "actor_id": actor_id,
                "data": {},
                "created_at": datetime.now(UTC),
                "read_at": None,
            }
        ]

    monkeypatch.setattr(
        notification_api,
        "list_user_notifications",
        fake_list,
    )

    response = client.get("/api/notifications")

    assert response.status_code == 200

    body = response.json()

    assert len(body) == 1
    assert body[0]["recipient_id"] == str(user_id)
    assert body[0]["issue_key"] == "DEMO-1"


def test_unread_count_scoped_to_authenticated_user(
    authenticated_client,
    monkeypatch,
):
    client, _, session = authenticated_client

    def fake_count(db, user_id, authorization):
        assert authorization == "Bearer test-token"
        assert db is session
        assert user_id == authenticated_client[1]
        return 2

    monkeypatch.setattr(
        notification_api,
        "get_unread_count",
        fake_count,
    )

    response = client.get(
        "/api/notifications/unread-count",
    )

    assert response.status_code == 200
    assert response.json() == {"unread_count": 2}


def test_mark_read_uses_authenticated_user(
    authenticated_client,
    monkeypatch,
):
    client, _, session = authenticated_client
    target_notification_id = uuid4()

    called = []

    def fake_mark(db, notification_id, user_id, authorization):
        assert authorization == "Bearer test-token"
        assert db is session
        assert notification_id == target_notification_id
        assert user_id == authenticated_client[1]
        called.append(True)

    monkeypatch.setattr(
        notification_api,
        "mark_notification_read",
        fake_mark,
    )

    response = client.patch(
        f"/api/notifications/{target_notification_id}/read",
    )

    assert response.status_code == 204
    assert called == [True]


def test_mark_read_rejects_other_users_notification(
    authenticated_client,
    monkeypatch,
):
    client, _, _ = authenticated_client

    def fake_mark(*args, **kwargs):
        raise HTTPException(
            status_code=404,
            detail="Notification not found",
        )

    monkeypatch.setattr(
        notification_api,
        "mark_notification_read",
        fake_mark,
    )

    response = client.patch(
        f"/api/notifications/{uuid4()}/read",
    )

    assert response.status_code == 404


def test_notification_limit_validation(authenticated_client):
    client, _, _ = authenticated_client

    response = client.get("/api/notifications?limit=101")

    assert response.status_code == 422
