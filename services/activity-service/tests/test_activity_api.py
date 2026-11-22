from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from app.api import activity as activity_api
from app.main import app
from fastapi.testclient import TestClient

ISSUE_ID = UUID("11111111-1111-4111-8111-111111111111")
ENTRY_ID = UUID("22222222-2222-4222-8222-222222222222")
ACTOR_ID = UUID("33333333-3333-4333-8333-333333333333")


@pytest.fixture
def client():
    return TestClient(app)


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
