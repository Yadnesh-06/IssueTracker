import uuid

from app.main import app
from app.models import Project, ProjectMember
from common.auth import CurrentUser, get_current_user


def authenticate_client(client):
    user = CurrentUser(
        id=uuid.uuid4(),
        username="project_test_user",
    )
    app.dependency_overrides[get_current_user] = lambda: user
    return user


def test_create_project(client):
    user = authenticate_client(client)

    response = client.post(
        "/api/projects",
        json={
            "key": "TEST",
            "name": "Test Project",
        },
    )

    assert response.status_code == 201

    data = response.json()
    assert data["key"] == "TEST"
    assert data["name"] == "Test Project"
    assert data["issue_counter"] == 0
    assert data["created_by"] == str(user.id)
    assert data["id"] is not None
    assert data["created_at"] is not None


def test_create_project_with_duplicate_key_returns_409(client):
    authenticate_client(client)

    payload = {
        "key": "DUPL",
        "name": "Duplicate Project",
    }

    first_response = client.post("/api/projects", json=payload)
    second_response = client.post("/api/projects", json=payload)

    assert first_response.status_code == 201
    assert second_response.status_code == 409
    assert second_response.json()["code"] == "PROJECT_KEY_TAKEN"


def test_create_project_with_invalid_key_returns_422(client):
    authenticate_client(client)

    response = client.post(
        "/api/projects",
        json={
            "key": "invalid-key",
            "name": "Invalid Project",
        },
    )

    assert response.status_code == 422


def test_list_projects(client, db_session):
    user = authenticate_client(client)

    suffix = "".join(
        chr(ord("A") + int(char, 16) % 26) for char in uuid.uuid4().hex[:6]
    )

    projects = [
        Project(
            key=f"A{suffix}",
            name="Project A",
            issue_counter=0,
        ),
        Project(
            key=f"B{suffix}",
            name="Project B",
            issue_counter=0,
        ),
    ]

    db_session.add_all(projects)
    db_session.flush()
    db_session.add_all(
        [
            ProjectMember(project_id=project.id, user_id=user.id, role="admin")
            for project in projects
        ]
    )
    db_session.flush()

    response = client.get("/api/projects")

    assert response.status_code == 200

    data = response.json()
    returned_keys = {project["key"] for project in data}

    assert f"A{suffix}" in returned_keys
    assert f"B{suffix}" in returned_keys


def test_list_projects_supports_pagination(client, db_session):
    user = authenticate_client(client)

    suffix = "".join(
        chr(ord("A") + int(char, 16) % 26) for char in uuid.uuid4().hex[:6]
    )

    projects = [
        Project(
            key=f"{prefix}{suffix}",
            name=f"Project {prefix}",
            issue_counter=0,
        )
        for prefix in ("A", "B", "C")
    ]

    db_session.add_all(projects)
    db_session.flush()
    db_session.add_all(
        [
            ProjectMember(project_id=project.id, user_id=user.id, role="admin")
            for project in projects
        ]
    )
    db_session.flush()

    response = client.get(
        "/api/projects",
        params={"limit": 1, "offset": 1},
    )

    assert response.status_code == 200

    data = response.json()
    assert len(data) == 1
    assert data[0]["key"] == f"B{suffix}"


def test_list_projects_without_authentication_returns_401(client):
    response = client.get("/api/projects")

    assert response.status_code == 401


def test_create_project_without_authentication_returns_401(client):
    response = client.post(
        "/api/projects",
        json={
            "key": "NOAU",
            "name": "Unauthenticated Project",
        },
    )

    assert response.status_code == 401
