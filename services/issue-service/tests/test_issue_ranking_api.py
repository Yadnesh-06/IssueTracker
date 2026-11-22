from uuid import uuid4

from app.main import app
from app.models import (
    Issue,
    IssuePriority,
    IssueStatus,
    IssueType,
    OutboxEvent,
    Project,
)
from app.models.project_member import ProjectMember
from common.auth import CurrentUser, get_current_user
from fastapi.testclient import TestClient
from sqlalchemy import func, select


def auth_headers():
    return {"Authorization": "Bearer test-access-token"}


def authenticate_client(client: TestClient):
    user = CurrentUser(id=uuid4(), username="rank_test_user")
    app.dependency_overrides[get_current_user] = lambda: user
    return user


def create_project(db_session, user_id):
    key = "P" + "".join(chr(ord("A") + int(char, 16)) for char in uuid4().hex[:6])
    project = Project(key=key, name="Rank test project", issue_counter=0)
    db_session.add(project)
    db_session.flush()
    db_session.add(ProjectMember(project_id=project.id, user_id=user_id, role="admin"))
    db_session.flush()
    return project


def create_issue(project, user_id, number, rank):
    return Issue(
        project_id=project.id,
        number=number,
        key=f"{project.key}-{number}",
        type=IssueType.TASK,
        title=f"Rank issue {number}",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=user_id,
        rank=rank,
    )


def test_rank_endpoint_moves_issue_between_neighbors_without_event(client, db_session):
    user = authenticate_client(client)
    project = create_project(db_session, user.id)
    above, moved, below = [
        create_issue(project, user.id, number, rank)
        for number, rank in [(1, "A"), (2, "z"), (3, "E")]
    ]
    db_session.add_all([above, moved, below])
    db_session.flush()
    before_event_count = db_session.scalar(select(func.count(OutboxEvent.id)))

    response = client.patch(
        f"/api/issues/{moved.id}/rank",
        headers=auth_headers(),
        json={"after_id": str(above.id), "before_id": str(below.id)},
    )

    assert response.status_code == 200
    assert response.json() == {"id": str(moved.id), "rank": "C"}
    ordered = db_session.scalars(
        select(Issue).where(Issue.project_id == project.id).order_by(Issue.rank)
    ).all()
    assert [issue.id for issue in ordered] == [above.id, moved.id, below.id], [
        (issue.key, issue.rank) for issue in ordered
    ]
    assert db_session.scalar(select(func.count(OutboxEvent.id))) == before_event_count


def test_rank_endpoint_rebalances_when_no_midpoint_exists(client, db_session):
    user = authenticate_client(client)
    project = create_project(db_session, user.id)
    above, below, moved = [
        create_issue(project, user.id, number, rank)
        for number, rank in [(1, "A"), (2, "A0"), (3, "z")]
    ]
    db_session.add_all([above, below, moved])
    db_session.flush()
    before_event_count = db_session.scalar(select(func.count(OutboxEvent.id)))

    response = client.patch(
        f"/api/issues/{moved.id}/rank",
        headers=auth_headers(),
        json={"after_id": str(above.id), "before_id": str(below.id)},
    )

    assert response.status_code == 200
    assert response.json()["rank"] != "z"
    ordered = db_session.scalars(
        select(Issue).where(Issue.project_id == project.id).order_by(Issue.rank)
    ).all()
    assert [issue.id for issue in ordered] == [above.id, moved.id, below.id], [
        (issue.key, issue.rank) for issue in ordered
    ]
    assert db_session.scalar(select(func.count(OutboxEvent.id))) == before_event_count


def test_rank_endpoint_rejects_nonadjacent_neighbors(client, db_session):
    user = authenticate_client(client)
    project = create_project(db_session, user.id)
    above, middle, below, moved = [
        create_issue(project, user.id, number, rank)
        for number, rank in [(1, "A"), (2, "C"), (3, "E"), (4, "z")]
    ]
    db_session.add_all([above, middle, below, moved])
    db_session.flush()

    response = client.patch(
        f"/api/issues/{moved.id}/rank",
        headers=auth_headers(),
        json={"after_id": str(above.id), "before_id": str(below.id)},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_RANK_MOVE"


def test_rank_endpoint_rejects_neighbor_from_another_project(client, db_session):
    user = authenticate_client(client)
    project = create_project(db_session, user.id)
    other_project = create_project(db_session, user.id)
    issue = create_issue(project, user.id, 1, "A")
    foreign_issue = create_issue(other_project, user.id, 1, "B")
    db_session.add_all([issue, foreign_issue])
    db_session.flush()

    response = client.patch(
        f"/api/issues/{issue.id}/rank",
        headers=auth_headers(),
        json={"after_id": str(foreign_issue.id)},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_RANK_MOVE"


def test_rank_endpoint_returns_404_for_missing_issue(client):
    authenticate_client(client)

    response = client.patch(
        f"/api/issues/{uuid4()}/rank",
        headers=auth_headers(),
        json={},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "ISSUE_NOT_FOUND"


def test_rank_endpoint_requires_authentication(client):
    response = client.patch(f"/api/issues/{uuid4()}/rank", json={})

    assert response.status_code == 401
