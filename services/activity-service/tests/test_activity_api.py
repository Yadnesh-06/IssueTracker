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
ENTRY_ID = UUID("22222222-2222-4222-8222-222222222222")
ACTOR_ID = UUID("33333333-3333-4333-8333-333333333333")
CURRENT_USER = CurrentUser(id=ACTOR_ID, username="alice")


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = lambda: CURRENT_USER
    return TestClient(app, headers={"Authorization": "Bearer test-token"})


@pytest.fixture(autouse=True)
def clear_dependency_overrides():
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def timeline_entry():
    return SimpleNamespace(
        id=ENTRY_ID,
        issue_id=ISSUE_ID,
        entry_type="status_changed",
        actor_id=ACTOR_ID,
        body=None,
        data={"from": "Open", "to": "In Progress"},
        created_at=datetime(2026, 11, 21, 5, 0, tzinfo=UTC),
        edited_at=None,
    )


def mock_session(monkeypatch):
    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = MagicMock()
    monkeypatch.setattr(activity_api, "SessionLocal", session_factory)
    monkeypatch.setattr(activity_api, "validate_issue", MagicMock())
    monkeypatch.setattr(
        activity_api, "get_comment", lambda *args: SimpleNamespace(issue_id=ISSUE_ID)
    )


def test_get_activity_returns_serialized_entries(
    client,
    timeline_entry,
    monkeypatch,
):
    mock_session(monkeypatch)

    monkeypatch.setattr(
        activity_api,
        "get_activity",
        lambda *args, **kwargs: ([timeline_entry], None, None),
    )

    response = client.get(f"/api/issues/{ISSUE_ID}/activity")

    assert response.status_code == 200
    body = response.json()

    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == str(ENTRY_ID)
    assert body["items"][0]["type"] == "status_changed"
    assert body["items"][0]["data"] == {
        "from": "Open",
        "to": "In Progress",
    }
    assert body["next_cursor"] is None


def test_activity_requires_signed_in_user():
    response = TestClient(app).get(f"/api/issues/{ISSUE_ID}/activity")
    assert response.status_code == 401


def test_create_comment_uses_signed_in_user(client, timeline_entry, monkeypatch):
    timeline_entry.entry_type = "comment"
    timeline_entry.body = "**Hello**"
    mock_session(monkeypatch)
    create = MagicMock(return_value=timeline_entry)
    monkeypatch.setattr(activity_api, "create_comment", create)
    monkeypatch.setattr(activity_api, "validate_issue", MagicMock())
    monkeypatch.setattr(activity_api, "publish_comment_added_best_effort", MagicMock())

    response = client.post(
        f"/api/issues/{ISSUE_ID}/comments",
        json={"body": "**Hello**"},
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 201
    assert response.json()["type"] == "comment"
    assert response.json()["body"] == "**Hello**"
    assert create.call_args.kwargs == {
        "issue_id": ISSUE_ID,
        "actor_id": ACTOR_ID,
        "body": "**Hello**",
    }


@pytest.mark.parametrize("body", ["", "   ", "\n\t"])
def test_create_comment_rejects_empty_body(client, body):
    response = client.post(
        f"/api/issues/{ISSUE_ID}/comments",
        json={"body": body},
        headers={"Authorization": "Bearer test-token"},
    )
    assert response.status_code == 422


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_comment_mutation_requires_signed_in_user(method):
    response = TestClient(app).request(
        method,
        f"/api/comments/{ENTRY_ID}",
        json={"body": "changed"} if method == "PATCH" else None,
    )
    assert response.status_code == 401


def test_edit_comment_rejects_non_owner(client, monkeypatch):
    mock_session(monkeypatch)

    def reject_owner(*args, **kwargs):
        raise activity_api.CommentNotOwnedError

    monkeypatch.setattr(activity_api, "update_comment", reject_owner)
    response = client.patch(
        f"/api/comments/{ENTRY_ID}",
        json={"body": "changed"},
    )

    assert response.status_code == 403
    assert response.json()["code"] == "COMMENT_FORBIDDEN"


def test_delete_comment_returns_not_found(client, monkeypatch):
    mock_session(monkeypatch)

    def missing_comment(*args, **kwargs):
        raise activity_api.CommentNotFoundError

    monkeypatch.setattr(activity_api, "delete_comment", missing_comment)
    response = client.delete(f"/api/comments/{ENTRY_ID}")

    assert response.status_code == 404
    assert response.json()["code"] == "COMMENT_NOT_FOUND"


def test_invalid_cursor_returns_422(client, monkeypatch):
    mock_session(monkeypatch)

    def raise_invalid_cursor(*args, **kwargs):
        raise ValueError("Invalid activity cursor")

    monkeypatch.setattr(
        activity_api,
        "get_activity",
        raise_invalid_cursor,
    )

    response = client.get(
        f"/api/issues/{ISSUE_ID}/activity",
        params={"cursor": "invalid"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_CURSOR"


def test_invalid_limit_returns_422(client):
    response = client.get(
        f"/api/issues/{ISSUE_ID}/activity",
        params={"limit": 101},
    )

    assert response.status_code == 422


def test_worklog_response_includes_total(client, monkeypatch):
    mock_session(monkeypatch)

    monkeypatch.setattr(
        activity_api,
        "get_activity",
        lambda *args, **kwargs: ([], None, 90),
    )

    response = client.get(
        f"/api/issues/{ISSUE_ID}/activity",
        params={"filter": "worklog"},
    )

    assert response.status_code == 200
    assert response.json()["worklog_total_minutes"] == 90


@pytest.mark.parametrize(
    ("method", "path", "json"),
    [
        ("GET", f"/api/issues/{ISSUE_ID}/activity?filter=comments", None),
        ("GET", f"/api/issues/{ISSUE_ID}/activity?filter=worklog", None),
        ("GET", f"/api/issues/{ISSUE_ID}/participants", None),
        ("POST", f"/api/issues/{ISSUE_ID}/worklogs", {"minutes": 30}),
        ("PATCH", f"/api/comments/{ENTRY_ID}", {"body": "Changed"}),
        ("DELETE", f"/api/comments/{ENTRY_ID}", None),
    ],
)
def test_private_issue_activity_is_inaccessible(
    client, monkeypatch, method, path, json
):
    mock_session(monkeypatch)
    monkeypatch.setattr(
        activity_api,
        "validate_issue",
        MagicMock(side_effect=activity_api.IssueNotFoundError),
    )
    response = client.request(method, path, json=json)
    assert response.status_code == 404
    assert response.json()["code"] == "ISSUE_NOT_FOUND"
    activity_api.validate_issue.assert_called_once_with(ISSUE_ID, "Bearer test-token")
