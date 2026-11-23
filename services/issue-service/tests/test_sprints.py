from uuid import UUID, uuid4

from app.models import Issue, IssueStatus, OutboxEvent, Project
from app.models.project_member import ProjectMember
from common.auth import CurrentUser, get_current_user


def auth_headers():
    return {"Authorization": "Bearer test-access-token"}


def authenticate_client(client):
    user = CurrentUser(id=uuid4(), username="sprint_test_user")
    from app.main import app

    app.dependency_overrides[get_current_user] = lambda: user
    return user


def _project(db_session, user_id):
    suffix = "".join(chr(ord("A") + int(char, 16)) for char in uuid4().hex[:6])
    project = Project(key=f"S{suffix}", name="Sprint project", issue_counter=0)
    db_session.add(project)
    db_session.flush()
    db_session.add(ProjectMember(project_id=project.id, user_id=user_id, role="admin"))
    db_session.flush()
    return project


def _sprint(client, project_id, name="Sprint 1"):
    return client.post(
        "/api/sprints",
        headers=auth_headers(),
        json={"project_id": str(project_id), "name": name},
    )


def test_sprint_lifecycle_enforces_one_active_and_completion_rules(client, db_session):
    user = authenticate_client(client)
    project = _project(db_session, user.id)
    first = _sprint(client, project.id)
    second = _sprint(client, project.id, "Sprint 2")
    assert first.status_code == second.status_code == 201

    first_id = first.json()["id"]
    second_id = second.json()["id"]
    assert first.json()["state"] == "planned"
    assert (
        client.post(
            f"/api/sprints/{first_id}/complete", headers=auth_headers()
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/sprints/{first_id}/start", headers=auth_headers()
        ).status_code
        == 200
    )
    conflict = client.post(f"/api/sprints/{second_id}/start", headers=auth_headers())
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "ACTIVE_SPRINT_EXISTS"

    unfinished = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type="task",
        title="Open",
        status=IssueStatus.IN_PROGRESS,
        priority="none",
        reporter_id=user.id,
        sprint_id=UUID(first_id),
        rank="a0",
    )
    done = Issue(
        project_id=project.id,
        number=2,
        key=f"{project.key}-2",
        type="task",
        title="Done",
        status=IssueStatus.DONE,
        priority="none",
        reporter_id=user.id,
        sprint_id=UUID(first_id),
        rank="a1",
    )
    db_session.add_all([unfinished, done])
    db_session.flush()

    completed = client.post(f"/api/sprints/{first_id}/complete", headers=auth_headers())
    assert completed.status_code == 200
    assert completed.json()["sprint"]["state"] == "completed"
    assert completed.json()["moved_issue_ids"] == [str(unfinished.id)]
    db_session.refresh(unfinished)
    db_session.refresh(done)
    assert unfinished.sprint_id is None
    assert unfinished.status == IssueStatus.IN_PROGRESS
    assert done.sprint_id == UUID(first_id)
    assert done.status == IssueStatus.DONE
    moved_event = db_session.query(OutboxEvent).filter_by(type="issue.updated").one()
    assert moved_event.payload["payload"]["actor_id"] == str(user.id)
    assert moved_event.payload["payload"]["changes"] == [
        {"field": "sprint_id", "from": first_id, "to": None}
    ]
    assert (
        client.post(
            f"/api/sprints/{first_id}/complete", headers=auth_headers()
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/sprints/{second_id}/start", headers=auth_headers()
        ).status_code
        == 200
    )


def test_sprint_assignment_and_filters(client, db_session):
    user = authenticate_client(client)
    project = _project(db_session, user.id)
    response = _sprint(client, project.id)
    sprint_id = response.json()["id"]
    assert response.status_code == 201

    issue = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type="task",
        title="Backlog",
        status=IssueStatus.TODO,
        priority="none",
        reporter_id=uuid4(),
        rank="a0",
    )
    db_session.add(issue)
    db_session.flush()
    patch = client.patch(
        f"/api/issues/{issue.id}", headers=auth_headers(), json={"sprint_id": sprint_id}
    )
    assert patch.status_code == 200
    assert patch.json()["sprint_id"] == sprint_id
    assert patch.json()["status"] == IssueStatus.TODO.value
    assert patch.json()["title"] == "Backlog"
    assert patch.json()["priority"] == "none"
    db_session.refresh(issue)
    assert str(issue.sprint_id) == sprint_id

    backlog = client.get(
        "/api/issues",
        headers=auth_headers(),
        params={"project": str(project.id), "sprint": "none"},
    )
    assert str(issue.id) not in [row["id"] for row in backlog.json()["items"]]
    by_id = client.get(
        "/api/issues", headers=auth_headers(), params={"sprint": sprint_id}
    )
    assert [row["id"] for row in by_id.json()["items"]] == [str(issue.id)]


def test_sprint_requires_auth_and_rejects_unknown_project(client):
    response = client.post(
        "/api/sprints", json={"project_id": str(uuid4()), "name": "Sprint"}
    )
    assert response.status_code == 401

    authenticate_client(client)
    response = client.post(
        "/api/sprints",
        headers=auth_headers(),
        json={"project_id": str(uuid4()), "name": "Sprint"},
    )
    assert response.status_code == 404
    assert response.json()["code"] == "PROJECT_NOT_FOUND"


def test_active_filter_requires_project(client):
    authenticate_client(client)
    response = client.get(
        "/api/issues", headers=auth_headers(), params={"sprint": "active"}
    )
    assert response.status_code == 422
    assert response.json()["code"] == "PROJECT_REQUIRED"


def test_completed_and_cross_project_sprints_cannot_be_assigned(client, db_session):
    user = authenticate_client(client)
    project = _project(db_session, user.id)
    other_project = _project(db_session, user.id)
    issue = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type="task",
        title="Issue",
        status=IssueStatus.TODO,
        priority="none",
        reporter_id=uuid4(),
        rank="a0",
    )
    db_session.add(issue)
    db_session.flush()

    foreign_sprint = _sprint(client, other_project.id)
    response = client.patch(
        f"/api/issues/{issue.id}",
        headers=auth_headers(),
        json={"sprint_id": foreign_sprint.json()["id"]},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_SPRINT"

    sprint = _sprint(client, project.id)
    sprint_id = sprint.json()["id"]
    assert (
        client.patch(
            f"/api/sprints/{sprint_id}",
            headers=auth_headers(),
            json={"start_date": "2026-11-22", "end_date": "2026-11-21"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/sprints/{sprint_id}/start", headers=auth_headers()
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/sprints/{sprint_id}/complete", headers=auth_headers()
        ).status_code
        == 200
    )

    response = client.patch(
        f"/api/issues/{issue.id}",
        headers=auth_headers(),
        json={"sprint_id": sprint_id},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_SPRINT"
    assert (
        client.patch(
            f"/api/sprints/{sprint_id}",
            headers=auth_headers(),
            json={"goal": "Changed"},
        ).status_code
        == 409
    )
