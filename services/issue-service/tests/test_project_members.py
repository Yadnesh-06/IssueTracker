from uuid import uuid4

import pytest
from app.api import projects
from app.main import app
from common.auth import CurrentUser, get_current_user


@pytest.fixture
def membership_context(client):
    def login(user_id):
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            id=user_id, username="tester"
        )

    admin, member, outsider = uuid4(), uuid4(), uuid4()
    login(admin)
    project = client.post("/api/projects", json={"key": "MEMBERS", "name": "Members"})
    assert project.status_code == 201
    path = f"/api/projects/{project.json()['id']}/members"
    return login, path, admin, member, outsider


def test_membership_lifecycle(client, membership_context, monkeypatch):
    login, path, admin, member, outsider = membership_context
    monkeypatch.setattr(projects, "validate_active_user", lambda user_id: user_id == member)
    assert [(row["user_id"], row["role"]) for row in client.get(path).json()] == [
        (str(admin), "admin")
    ]
    assert client.post(path, json={"user_id": str(outsider)}).status_code == 422
    response = client.post(path, json={"user_id": str(member)})
    assert response.status_code == 201
    assert response.json()["role"] == "member"
    assert client.post(path, json={"user_id": str(member)}).status_code == 409
    assert client.delete(f"{path}/{admin}").status_code == 409

    login(member)
    assert len(client.get(path).json()) == 2
    assert client.post(path, json={"user_id": str(outsider)}).status_code == 403
    assert client.delete(f"{path}/{member}").status_code == 403

    login(outsider)
    assert client.get(path).status_code == 404
    assert client.post(path, json={"user_id": str(outsider)}).status_code == 404

    login(admin)
    assert client.delete(f"{path}/{member}").status_code == 204
    login(member)
    assert client.get(path).status_code == 404


def test_member_validation_unavailable(client, membership_context, monkeypatch):
    _, path, _, member, _ = membership_context

    def unavailable(_):
        raise projects.AuthServiceUnavailableError()

    monkeypatch.setattr(projects, "validate_active_user", unavailable)
    assert client.post(path, json={"user_id": str(member)}).status_code == 503
    assert len(client.get(path).json()) == 1
