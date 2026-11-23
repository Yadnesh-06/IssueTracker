from uuid import uuid4

import pytest
from app.main import app
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.parametrize(
    "method",
    ["get", "post", "delete"],
)
def test_watcher_endpoints_require_authentication(
    client,
    method,
):
    issue_id = uuid4()
    url = f"/api/issues/{issue_id}/watchers"

    response = getattr(client, method)(url)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "method",
    ["get", "post", "delete"],
)
def test_watcher_endpoints_reject_invalid_tokens(
    client,
    method,
    jwt_verification_key,
):
    issue_id = uuid4()
    url = f"/api/issues/{issue_id}/watchers"

    response = getattr(client, method)(
        url,
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401


@pytest.mark.parametrize("method", ["GET", "POST", "DELETE"])
def test_watcher_operations_deny_private_issues(client, monkeypatch, method):
    from app.database import get_db
    from app.services import issue_access
    from common.auth import CurrentUser, get_current_user

    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=uuid4(), username="former_member"
    )
    app.dependency_overrides[get_db] = lambda: object()
    monkeypatch.setattr(issue_access, "accessible_issues", lambda *args: set())
    try:
        response = client.request(
            method,
            f"/api/issues/{uuid4()}/watchers",
            headers={"Authorization": "Bearer test-token"},
        )
        assert response.status_code == 404
        assert response.json()["code"] == "ISSUE_NOT_FOUND"
    finally:
        app.dependency_overrides.clear()
