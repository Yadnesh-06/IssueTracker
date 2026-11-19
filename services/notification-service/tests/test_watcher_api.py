from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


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
