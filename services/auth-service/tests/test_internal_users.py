from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.models.user import User, UserStatus


@pytest.fixture(autouse=True)
def service_token(monkeypatch):
    monkeypatch.setattr(get_settings(), "INTERNAL_SERVICE_TOKEN", "test-service-token")


@pytest.mark.parametrize("token", [None, "", "wrong"])
def test_internal_user_requires_service_token(client, token):
    headers = {} if token is None else {"X-Service-Token": token}
    response = client.get(f"/internal/users/{uuid4()}", headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN_SERVICE"


@pytest.mark.parametrize("status", [*UserStatus, None])
def test_internal_user_lookup(client, db_session, status):
    user_id = uuid4()
    if status is not None:
        db_session.add(
            User(
                id=user_id,
                username=f"test_{user_id.hex}",
                password_hash="unused",
                status=status,
            )
        )
        db_session.flush()

    response = client.get(
        f"/internal/users/{user_id}", headers={"X-Service-Token": "test-service-token"}
    )
    if status is None:
        assert response.status_code == 404
    else:
        assert response.status_code == 200
        assert response.json() == {"id": str(user_id), "status": status.value}
