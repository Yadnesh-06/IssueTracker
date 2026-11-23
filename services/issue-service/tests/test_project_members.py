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
    monkeypatch.setattr(
        projects, "validate_active_user", lambda user_id: user_id == member
    )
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


def test_private_resources_follow_membership(client, membership_context, monkeypatch):
    login, path, admin, member, outsider = membership_context
    project_id = path.split("/")[-2]
    monkeypatch.setattr(
        projects, "validate_active_user", lambda user_id: user_id == member
    )
    issue_data = {
        "project_id": project_id,
        "type": "task",
        "title": "Private issue",
        "description": "Private details",
        "priority": "low",
    }
    assert (
        client.post(
            "/api/issues", json={**issue_data, "assignee_id": str(outsider)}
        ).status_code
        == 422
    )
    issue = client.post("/api/issues", json=issue_data)
    assert issue.status_code == 201
    issue_id = issue.json()["id"]
    sprint = client.post(
        "/api/sprints", json={"project_id": project_id, "name": "Private"}
    )
    assert sprint.status_code == 201
    sprint_id = sprint.json()["id"]
    assert client.post(path, json={"user_id": str(member)}).status_code == 201

    def assert_hidden():
        assert client.get("/api/projects").json() == []
        assert client.get("/api/issues").json()["total"] == 0
        assert client.get("/api/sprints").json()["items"] == []
        assert client.get(f"/api/issues?project={project_id}").status_code == 404
        assert client.get(f"/api/sprints?project={project_id}").status_code == 404
        assert client.get(f"/api/issues/{issue_id}").status_code == 404
        assert client.get(f"/internal/issues/{issue_id}").status_code == 404
        assert client.post("/internal/issues/accessible", json=[issue_id]).json() == []
        assert (
            client.patch(
                f"/api/issues/{issue_id}", json={"title": "Changed"}
            ).status_code
            == 404
        )
        assert client.post(f"/api/sprints/{sprint_id}/start").status_code == 404

    login(outsider)
    assert_hidden()
    login(member)
    assert client.get(f"/api/issues/{issue_id}").status_code == 200
    assert client.get(f"/internal/issues/{issue_id}").status_code == 200
    assert client.post("/internal/issues/accessible", json=[issue_id]).json() == [
        issue_id
    ]
    assert client.get(f"/api/sprints?project={project_id}").status_code == 200
    login(admin)
    assert client.delete(f"{path}/{member}").status_code == 204
    login(member)
    assert_hidden()


def test_delete_issue_requires_reporter_membership_and_hides_deleted_issue(
    client, membership_context, monkeypatch
):
    login, path, admin, member, outsider = membership_context
    project_id = path.split("/")[-2]
    monkeypatch.setattr(projects, "validate_active_user", lambda _: True)
    assert client.post(path, json={"user_id": str(member)}).status_code == 201
    login(member)
    issue = client.post(
        "/api/issues",
        json={
            "project_id": project_id,
            "type": "task",
            "title": "Reporter issue",
            "description": "Details",
            "priority": "low",
        },
    )
    assert issue.status_code == 201
    issue_id = issue.json()["id"]

    login(outsider)
    assert client.delete(f"/api/issues/{issue_id}").status_code == 404
    login(admin)
    assert client.delete(f"/api/issues/{issue_id}").status_code == 403
    assert client.get(f"/api/issues/{issue_id}").status_code == 200
    assert client.delete(f"{path}/{member}").status_code == 204
    login(member)
    assert client.delete(f"/api/issues/{issue_id}").status_code == 404
    login(admin)
    assert client.post(path, json={"user_id": str(member)}).status_code == 201
    login(member)
    assert client.delete(f"/api/issues/{issue_id}").status_code == 204
    assert client.get(f"/api/issues/{issue_id}").status_code == 404
    assert client.get(f"/internal/issues/{issue_id}").status_code == 404
    assert client.post("/internal/issues/accessible", json=[issue_id]).json() == []
    assert client.get(f"/api/issues?project={project_id}").json()["total"] == 0


def test_reporter_cannot_delete_issue_with_subtasks(client, membership_context):
    _, path, _, _, _ = membership_context
    project_id = path.split("/")[-2]
    data = {
        "project_id": project_id,
        "type": "task",
        "title": "Parent",
        "description": "Details",
        "priority": "low",
    }
    parent = client.post("/api/issues", json=data)
    assert parent.status_code == 201
    parent_id = parent.json()["id"]
    child = client.post("/api/issues", json={**data, "title": "Child", "parent_id": parent_id})
    assert child.status_code == 201
    response = client.delete(f"/api/issues/{parent_id}")
    assert response.status_code == 409
    assert response.json()["code"] == "HAS_SUBTASKS"
    assert client.get(f"/api/issues/{parent_id}").status_code == 200
    assert client.get(f"/api/issues/{child.json()['id']}").status_code == 200


def test_create_unassigned_child_and_reject_inactive_member(
    client, membership_context, monkeypatch
):
    _, path, _, member, _ = membership_context
    project_id = path.split("/")[-2]
    monkeypatch.setattr(projects, "validate_active_user", lambda _: True)
    assert client.post(path, json={"user_id": str(member)}).status_code == 201
    monkeypatch.setattr(
        "app.services.issue_service.validate_active_user", lambda _: False
    )
    data = {
        "project_id": project_id,
        "title": "Parent",
        "description": "Parent details",
        "type": "task",
        "priority": "medium",
    }
    parent = client.post("/api/issues", json=data)
    assert parent.status_code == 201
    child_data = {**data, "title": "Child", "parent_id": parent.json()["id"]}
    invalid = client.post(
        "/api/issues", json={**child_data, "assignee_id": str(member)}
    )
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "INVALID_ASSIGNEE"
    child = client.post("/api/issues", json=child_data)
    assert child.status_code == 201
    assert child.json()["parent_id"] == parent.json()["id"]
    assert child.json()["assignee_id"] is None
