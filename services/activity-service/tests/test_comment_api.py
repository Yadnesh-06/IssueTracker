from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from app.api import activity as activity_api
from app.main import app
from app.services import comment_service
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
    yield TestClient(app, headers={"Authorization": "Bearer test-token"})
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
        entry_type="comment",
        body="**Markdown** comment",
        data={},
        created_at=datetime(2026, 11, 21, 5, 0, tzinfo=UTC),
        edited_at=None,
    )

    monkeypatch.setattr(activity_api, "validate_issue", MagicMock(return_value="TEST-1"))
    call_order = []

    create = MagicMock(
        side_effect=lambda *args, **kwargs: call_order.append("create") or comment
    )

    def fake_publish_comment_added(created_comment, issue_key):
        call_order.append("publish")
        assert created_comment is comment
        assert issue_key == "TEST-1"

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
    assert response.json() == {
        "id": str(COMMENT_ID),
        "issue_id": str(ISSUE_ID),
        "actor_id": str(ACTOR_ID),
        "type": "comment",
        "body": "**Markdown** comment",
        "data": {},
        "created_at": "2026-11-21T05:00:00Z",
        "edited_at": None,
    }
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
    publish.assert_called_once_with(comment, "TEST-1")
    assert call_order == ["create", "publish"]


def test_add_comment_remains_created_when_publish_fails(client, monkeypatch):
    session = mock_session(monkeypatch)

    def populate_generated_fields(comment):
        comment.id = COMMENT_ID
        comment.created_at = datetime(2026, 11, 21, 5, 0, tzinfo=UTC)

    session.refresh.side_effect = populate_generated_fields
    monkeypatch.setattr(activity_api, "validate_issue", MagicMock(return_value="TEST-1"))
    publish = MagicMock(side_effect=RuntimeError("RabbitMQ unavailable"))
    monkeypatch.setattr(comment_service, "publish_comment_added", publish)

    response = client.post(
        f"/api/issues/{ISSUE_ID}/comments",
        json={"body": "A comment"},
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(COMMENT_ID)
    session.commit.assert_called_once_with()
    publish.assert_called_once_with(session.add.call_args.args[0], "TEST-1")


def test_add_comment_registers_one_post_route():
    routes = [
        route
        for route in activity_api.router.routes
        if route.path == "/api/issues/{issue_id}/comments" and "POST" in route.methods
    ]
    assert len(routes) == 1


def test_add_comment_rejects_missing_authentication(monkeypatch):
    app.dependency_overrides.clear()
    client = TestClient(app)

    response = client.post(
        f"/api/issues/{ISSUE_ID}/comments",
        json={"body": "A comment"},
    )

    assert response.status_code == 401


def test_add_comment_returns_404_for_unknown_or_inaccessible_issue(client, monkeypatch):
    session = mock_session(monkeypatch)
    publish = MagicMock()
    monkeypatch.setattr(activity_api, "publish_comment_added_best_effort", publish)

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
    session.add.assert_not_called()
    publish.assert_not_called()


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
