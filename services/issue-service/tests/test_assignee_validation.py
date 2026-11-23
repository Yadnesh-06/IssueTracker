from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from app.services import auth_client


@pytest.fixture(autouse=True)
def auth_environment(monkeypatch):
    monkeypatch.setenv("AUTH_INTERNAL_URL", "http://auth/")
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "test-service-token")


@pytest.mark.parametrize(
    ("status", "expected"),
    [("active", True), ("disabled", False), ("deleted", False), (None, False)],
)
def test_active_user_status(monkeypatch, status, expected):
    user_id = uuid4()
    request = httpx.Request("GET", f"http://auth/internal/users/{user_id}")
    response = (
        httpx.Response(404, request=request)
        if status is None
        else httpx.Response(
            200, json={"id": str(user_id), "status": status}, request=request
        )
    )
    get = Mock(return_value=response)
    monkeypatch.setattr(httpx, "get", get)

    assert auth_client.validate_active_user(user_id) is expected
    get.assert_called_once_with(
        str(request.url), headers={"X-Service-Token": "test-service-token"}, timeout=2.0
    )
    get.return_value = httpx.Response(
        200, json={"id": str(user_id), "status": "disabled"}, request=request
    )
    assert auth_client.validate_active_user(user_id) is False
    assert get.call_count == 2


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout("timed out"),
        httpx.ConnectError("connection failed"),
        httpx.Response(503, request=httpx.Request("GET", "http://auth")),
        httpx.Response(403, request=httpx.Request("GET", "http://auth")),
        httpx.Response(
            200, content=b"invalid", request=httpx.Request("GET", "http://auth")
        ),
        httpx.Response(
            200, json={"status": "active"}, request=httpx.Request("GET", "http://auth")
        ),
    ],
)
def test_auth_failure_allows_retry(monkeypatch, failure):
    user_id = uuid4()
    get = Mock(
        side_effect=[
            failure,
            httpx.Response(
                200,
                json={"id": str(user_id), "status": "active"},
                request=httpx.Request("GET", "http://auth"),
            ),
        ]
    )
    monkeypatch.setattr(httpx, "get", get)

    with pytest.raises(auth_client.AuthServiceUnavailableError):
        auth_client.validate_active_user(user_id)
    assert auth_client.validate_active_user(user_id) is True
    assert get.call_count == 2
