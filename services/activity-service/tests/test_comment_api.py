from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from app.api import activity as activity_api
from app.main import app
from common.auth import CurrentUser, get_current_user
from fastapi.testclient import TestClient

ISSUE_ID = UUID("11111111-1111-4111-8111-111111111111")
COMMENT_ID = UUID("22222222-2222-4222-8222-222222222222")
ACTOR_ID = UUID("33333333-3333-4333-8333-333333333333")


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=ACTOR_ID,
        username="commenter",
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def mock_session(monkeypatch):
    session = MagicMock()
    factory = MagicMock()
    factory.return_value.__enter__.return_value = session
    monkeypatch.setattr(activity_api, "SessionLocal", factory)
    return session


def test_add_comment_returns_created_comment(client, monkeypatch):
    session = mock_session(monkeypatch)
    comment = SimpleNamespace(
        id=COMMENT_ID,
        issue_id=ISSUE_ID,
        actor_id=ACTOR_ID,
        body="**Markdown** comment",
        created_at=datetime(2026, 11, 21, 5, 0, tzinfo=UTC),
    )

    monkeypatch.setattr(activity_api, "validate_issue", MagicMock())
    call_order = []

    create = MagicMock(
        side_effect=lambda *args, **kwargs: (
            call_order.append("create") or comment
        )
    )

    def fake_publish_comment_added(created_comment):
        call_order.append("publish")
        assert created_comment is comment

    monkeypatch.setattr(
        activity_api,
        "create_comment",
        create,
    )
    publish = MagicMock(side_effect=fake_publish_comment_added)
    monkeypatch.setattr(
        activity_api,
        "publish_comment_added_best_effort",
        publish,
    )

    response = client.post(
        f"/api/issues/{ISSUE_ID}/comments",
        json={"body": "**Markdown** comment"},
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(COMMENT_ID)
    assert response.json()["body"] == "**Markdown** comment"
    activity_api.validate_issue.assert_called_once_with(
        ISSUE_ID,
        "Bearer test-token",
    )
    create.assert_called_once_with(
        session,
        issue_id=ISSUE_ID,
        actor_id=ACTOR_ID,
        body="**Markdown** comment",
    )
    publish.assert_called_once_with(comment)
    assert call_order == ["create", "publish"]


def test_add_comment_rejects_missing_authentication(monkeypatch):
    app.dependency_overrides.clear()
    client = TestClient(app)

    response = client.post(
        f"/api/issues/{ISSUE_ID}/comments",
        json={"body": "A comment"},
    )

    assert response.status_code == 401


def test_add_comment_returns_404_for_unknown_issue(client, monkeypatch):
    mock_session(monkeypatch)

    from app.services.issue_client import IssueNotFoundError

    monkeypatch.setattr(
        activity_api,
        "validate_issue",
        MagicMock(side_effect=IssueNotFoundError()),
    )

    response = client.post(
        f"/api/issues/{ISSUE_ID}/comments",
        json={"body": "A comment"},
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "ISSUE_NOT_FOUND"


def test_add_comment_returns_503_when_issue_service_unavailable(
    client,
    monkeypatch,
):
    mock_session(monkeypatch)

    from app.services.issue_client import IssueServiceUnavailableError

    monkeypatch.setattr(
        activity_api,
        "validate_issue",
        MagicMock(side_effect=IssueServiceUnavailableError()),
    )

    response = client.post(
        f"/api/issues/{ISSUE_ID}/comments",
        json={"body": "A comment"},
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 503
    assert response.json()["code"] == "ISSUE_SERVICE_UNAVAILABLE"


def test_add_comment_rejects_empty_body(client):
    response = client.post(
        f"/api/issues/{ISSUE_ID}/comments",
        json={"body": ""},
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 422


def test_edit_comment_returns_updated_comment(client, monkeypatch):
    mock_session(monkeypatch)
    comment = SimpleNamespace(
        id=COMMENT_ID,
        issue_id=ISSUE_ID,
        actor_id=ACTOR_ID,
        body="Updated comment",
        created_at=datetime(2026, 11, 21, 5, 0, tzinfo=UTC),
        edited_at=datetime(2026, 11, 21, 6, 0, tzinfo=UTC),
    )

    monkeypatch.setattr(
        activity_api,
        "edit_comment",
        MagicMock(return_value=comment),
    )

    response = client.patch(
        f"/api/issues/{ISSUE_ID}/comments/{COMMENT_ID}",
        json={"body": "Updated comment"},
    )

    assert response.status_code == 200
    assert response.json()["body"] == "Updated comment"


def test_edit_comment_rejects_non_author(client, monkeypatch):
    mock_session(monkeypatch)

    monkeypatch.setattr(
        activity_api,
        "edit_comment",
        MagicMock(return_value=None),
    )

    response = client.patch(
        f"/api/issues/{ISSUE_ID}/comments/{COMMENT_ID}",
        json={"body": "Unauthorized edit"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "COMMENT_NOT_FOUND"


def test_delete_comment_returns_204(client, monkeypatch):
    mock_session(monkeypatch)

    monkeypatch.setattr(
        activity_api,
        "delete_comment",
        MagicMock(return_value=SimpleNamespace(id=COMMENT_ID)),
    )

    response = client.delete(
        f"/api/issues/{ISSUE_ID}/comments/{COMMENT_ID}",
    )

    assert response.status_code == 204
    assert response.content == b""


def test_delete_comment_rejects_non_author(client, monkeypatch):
    mock_session(monkeypatch)

    monkeypatch.setattr(
        activity_api,
        "delete_comment",
        MagicMock(return_value=None),
    )

    response = client.delete(
        f"/api/issues/{ISSUE_ID}/comments/{COMMENT_ID}",
    )

    assert response.status_code == 404
    assert response.json()["code"] == "COMMENT_NOT_FOUND"


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_comment_modification_rejects_missing_authentication(method):
    app.dependency_overrides.clear()
    client = TestClient(app)

    url = f"/api/issues/{ISSUE_ID}/comments/{COMMENT_ID}"

    if method == "patch":
        response = client.patch(url, json={"body": "Updated comment"})
    else:
        response = client.delete(url)

    assert response.status_code == 401
