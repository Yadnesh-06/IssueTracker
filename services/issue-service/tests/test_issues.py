from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Annotated
from unittest.mock import patch
from uuid import uuid4

import pytest
from app.database import get_db
from app.main import app
from app.models import Issue, IssuePriority, IssueStatus, IssueType, Project
from app.models.project_member import ProjectMember
from app.services.auth_client import AuthServiceUnavailableError
from app.services.issue_service import (
    InvalidAssigneeError,
    InvalidParentIssueError,
    IssueHasSubtasksError,
    IssueNotFoundError,
    IssueNotReporterError,
    ParentIssueNotFoundError,
    ProjectNotFoundError,
)
from app.services.project_access import require_issue_access
from common.auth import CurrentUser, get_current_user
from fastapi import Depends
from fastapi.testclient import TestClient


def authenticate_client(client, user_id=None):
    user = CurrentUser(
        id=user_id or uuid4(),
        username="issue_test_user",
    )
    app.dependency_overrides[get_current_user] = lambda: user
    return user


def auth_headers():
    return {"Authorization": "Bearer test-access-token"}


@pytest.fixture
def stateless_client():
    def override_get_db():
        yield None

    app.dependency_overrides[get_db] = override_get_db

    def mock_issue_access(
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ):
        return uuid4()

    app.dependency_overrides[require_issue_access] = mock_issue_access

    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def make_issue(reporter_id):
    now = datetime.now(UTC)

    return SimpleNamespace(
        id=uuid4(),
        project_id=uuid4(),
        number=1,
        key="TEST-1",
        type=IssueType.TASK,
        title="Test issue",
        description=None,
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=reporter_id,
        assignee_id=None,
        parent_id=None,
        sprint_id=None,
        labels=[],
        story_points=Decimal(3),
        start_date=None,
        due_date=None,
        rank="000000000001",
        created_at=now,
        updated_at=now,
        parent_key=None,
        subtasks=[],
    )


@pytest.fixture
def issue_list_data(db_session):
    def project_key():
        suffix = "".join(chr(ord("A") + int(char, 16)) for char in uuid4().hex[:6])
        return f"P{suffix}"

    project = Project(
        key=project_key(),
        name="Issue list project",
        issue_counter=3,
    )
    other_project = Project(
        key=project_key(),
        name="Other issue list project",
        issue_counter=1,
    )
    db_session.add_all([project, other_project])
    db_session.flush()

    reporter_id = uuid4()
    assignee_id = uuid4()
    db_session.add_all(
        [
            ProjectMember(project_id=row.id, user_id=reporter_id, role="admin")
            for row in (project, other_project)
        ]
    )
    created_at = datetime(2026, 1, 1, tzinfo=UTC)
    parent = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type=IssueType.TASK,
        title="Parent Search task",
        status=IssueStatus.TODO,
        priority=IssuePriority.LOW,
        reporter_id=reporter_id,
        labels=["api"],
        rank="a0",
        created_at=created_at,
    )
    db_session.add(parent)
    db_session.flush()

    unassigned = Issue(
        project_id=project.id,
        number=2,
        key=f"{project.key}-2",
        type=IssueType.TASK,
        title="Search docs",
        status=IssueStatus.TODO,
        priority=IssuePriority.MEDIUM,
        reporter_id=reporter_id,
        parent_id=parent.id,
        labels=["api", "urgent"],
        rank="a1",
        created_at=created_at + timedelta(days=1),
    )
    assigned = Issue(
        project_id=project.id,
        number=3,
        key=f"{project.key}-3",
        type=IssueType.BUG,
        title="Search failure",
        status=IssueStatus.DONE,
        priority=IssuePriority.HIGH,
        reporter_id=reporter_id,
        assignee_id=assignee_id,
        parent_id=parent.id,
        labels=["api"],
        rank="a2",
        created_at=created_at + timedelta(days=2),
    )
    other = Issue(
        project_id=other_project.id,
        number=1,
        key=f"{other_project.key}-1",
        type=IssueType.TASK,
        title="Search docs in another project",
        status=IssueStatus.TODO,
        priority=IssuePriority.MEDIUM,
        reporter_id=reporter_id,
        labels=["api"],
        rank="a0",
        created_at=created_at + timedelta(days=3),
    )
    db_session.add_all([unassigned, assigned, other])
    db_session.flush()

    return {
        "project": project,
        "reporter_id": reporter_id,
        "parent": parent,
        "unassigned": unassigned,
        "assigned": assigned,
        "assignee_id": assignee_id,
    }


def test_create_issue_returns_201(client):
    user = authenticate_client(client)
    issue = make_issue(user.id)

    with (
        patch("app.api.issues.require_project_member"),
        patch(
            "app.api.issues.create_issue",
            return_value=issue,
        ) as create_issue_mock,
    ):
        response = client.post(
            "/api/issues",
            headers=auth_headers(),
            json={
                "project_id": str(issue.project_id),
                "type": "task",
                "title": "Test issue",
                "description": "Details",
                "priority": "low",
            },
        )

    assert response.status_code == 201
    assert response.json()["key"] == "TEST-1"
    assert response.json()["number"] == 1

    create_issue_mock.assert_called_once()
    assert create_issue_mock.call_args.kwargs["reporter_id"] == user.id


def test_get_issue_returns_details(stateless_client):
    authenticate_client(stateless_client)
    issue = make_issue(uuid4())
    issue.parent_key = "PARENT-1"
    issue.subtasks = [
        SimpleNamespace(
            id=uuid4(),
            key="TEST-2",
            title="Subtask",
            status=IssueStatus.IN_PROGRESS,
            priority=IssuePriority.HIGH,
            assignee_id=uuid4(),
            type=IssueType.TASK,
        )
    ]

    with patch(
        "app.api.issues.get_issue_details",
        return_value=issue,
    ) as get_issue_mock:
        response = stateless_client.get(
            f"/api/issues/{issue.id}",
            headers=auth_headers(),
        )

    assert response.status_code == 200
    assert response.json()["id"] == str(issue.id)
    assert response.json()["parent_key"] == "PARENT-1"
    assert response.json()["subtasks"][0]["key"] == "TEST-2"
    assert response.json()["subtasks"][0]["priority"] == "high"
    assert response.json()["sprint_id"] is None
    assert "number" not in response.json()
    get_issue_mock.assert_called_once()


def test_get_issue_without_authentication_returns_401(stateless_client):
    response = stateless_client.get(f"/api/issues/{uuid4()}")

    assert response.status_code == 401


def test_get_issue_for_nonexistent_id_returns_404(stateless_client):
    authenticate_client(stateless_client)

    with patch("app.api.issues.get_issue_details", return_value=None):
        response = stateless_client.get(
            f"/api/issues/{uuid4()}",
            headers=auth_headers(),
        )

    assert response.status_code == 404
    assert response.json()["code"] == "ISSUE_NOT_FOUND"


def test_delete_issue_requires_authentication(stateless_client):
    response = stateless_client.delete(f"/api/issues/{uuid4()}")

    assert response.status_code == 401


def test_delete_issue_returns_204_for_authenticated_reporter(stateless_client):
    user = authenticate_client(stateless_client)
    issue_id = uuid4()

    with patch("app.api.issues.delete_issue") as delete_mock:
        response = stateless_client.delete(
            f"/api/issues/{issue_id}",
            headers=auth_headers(),
        )

    assert response.status_code == 204
    assert response.content == b""
    delete_mock.assert_called_once()
    assert delete_mock.call_args.kwargs["issue_id"] == issue_id
    assert delete_mock.call_args.kwargs["actor_id"] == user.id


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_code"),
    [
        (IssueNotReporterError(), 403, "NOT_REPORTER"),
        (IssueHasSubtasksError(), 409, "HAS_SUBTASKS"),
        (IssueNotFoundError(), 404, "ISSUE_NOT_FOUND"),
    ],
)
def test_delete_issue_maps_domain_errors(
    stateless_client,
    error,
    expected_status,
    expected_code,
):
    authenticate_client(stateless_client)

    with patch(
        "app.api.issues.delete_issue",
        side_effect=error,
    ):
        response = stateless_client.delete(
            f"/api/issues/{uuid4()}",
            headers=auth_headers(),
        )

    assert response.status_code == expected_status
    assert response.json()["code"] == expected_code


def test_internal_issue_lookup_returns_activity_metadata(
    client,
    issue_list_data,
):
    authenticate_client(client, issue_list_data["reporter_id"])
    issue = issue_list_data["unassigned"]

    response = client.get(
        f"/internal/issues/{issue.id}",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": str(issue.id),
        "project_id": str(issue.project_id),
        "key": issue.key,
        "title": issue.title,
        "type": "task",
        "status": "todo",
        "priority": "medium",
        "assignee_id": None,
        "parent_id": str(issue.parent_id),
        "project_member_ids": [str(issue_list_data["reporter_id"])],
    }


def test_internal_issue_lookup_requires_authentication(stateless_client):
    response = stateless_client.get(f"/internal/issues/{uuid4()}")

    assert response.status_code == 401


def test_internal_issue_lookup_returns_404_for_unknown_issue(
    client,
):
    authenticate_client(client)

    response = client.get(
        f"/internal/issues/{uuid4()}",
        headers=auth_headers(),
    )

    assert response.status_code == 404
    assert response.json()["code"] == "ISSUE_NOT_FOUND"


def test_internal_issue_lookup_rejects_malformed_uuid(stateless_client):
    authenticate_client(stateless_client)

    response = stateless_client.get(
        "/internal/issues/not-a-uuid",
        headers=auth_headers(),
    )

    assert response.status_code == 422


def test_get_issue_with_malformed_uuid_returns_422(stateless_client):
    authenticate_client(stateless_client)

    response = stateless_client.get(
        "/api/issues/not-a-uuid",
        headers=auth_headers(),
    )

    assert response.status_code == 422


def test_list_issues_returns_snake_case_page_with_parent_key(
    client,
    issue_list_data,
):
    authenticate_client(client, issue_list_data["reporter_id"])
    project = issue_list_data["project"]

    response = client.get(
        "/api/issues",
        headers=auth_headers(),
        params={
            "project": str(project.id),
            "order": "rank",
            "limit": 1,
            "offset": 1,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"items", "total", "limit", "offset"}
    assert data["total"] == 3
    assert data["limit"] == 1
    assert data["offset"] == 1
    assert len(data["items"]) == 1

    item = data["items"][0]
    assert item["id"] == str(issue_list_data["unassigned"].id)
    assert item["parent_key"] == issue_list_data["parent"].key
    assert "assignee_id" in item
    assert "assigneeId" not in item
    assert item["sprint_id"] is None


def test_list_issues_default_order_and_maximum_limit(
    client,
    issue_list_data,
):
    authenticate_client(client, issue_list_data["reporter_id"])
    project = issue_list_data["project"]

    response = client.get(
        "/api/issues",
        headers=auth_headers(),
        params={"project": str(project.id), "limit": 100},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["limit"] == 100
    assert data["offset"] == 0
    assert data["total"] == 3
    assert [item["id"] for item in data["items"]] == [
        str(issue_list_data["assigned"].id),
        str(issue_list_data["unassigned"].id),
        str(issue_list_data["parent"].id),
    ]


def test_list_issues_combines_repeatable_filters_with_and(
    client,
    issue_list_data,
):
    authenticate_client(client, issue_list_data["reporter_id"])
    project = issue_list_data["project"]
    parent = issue_list_data["parent"]
    params = [
        ("project", str(project.id)),
        ("status", "todo"),
        ("status", "done"),
        ("priority", "medium"),
        ("priority", "high"),
        ("type", "task"),
        ("type", "bug"),
        ("assignee", "none"),
        ("label", "api"),
        ("parent", str(parent.id)),
        ("q", "sEaRcH"),
        ("order", "rank"),
    ]

    response = client.get(
        "/api/issues",
        headers=auth_headers(),
        params=params,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == [
        str(issue_list_data["unassigned"].id)
    ]


def test_list_issues_search_matches_title_typos_with_project_filters(
    client,
    issue_list_data,
):
    authenticate_client(client, issue_list_data["reporter_id"])
    project = issue_list_data["project"]
    response = client.get(
        "/api/issues",
        headers=auth_headers(),
        params={
            "project": str(project.id),
            "status": "todo",
            "q": "Serch docs",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == [
        str(issue_list_data["unassigned"].id)
    ]


def test_list_issues_search_is_case_insensitive_and_ranked_by_similarity(
    client,
    issue_list_data,
):
    authenticate_client(client, issue_list_data["reporter_id"])

    response = client.get(
        "/api/issues",
        headers=auth_headers(),
        params={
            "project": str(issue_list_data["project"].id),
            "q": "sEaRcH",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert data["items"][0]["id"] == str(issue_list_data["unassigned"].id)


def test_list_issues_search_with_short_query_uses_substring_match(
    client,
    issue_list_data,
):
    authenticate_client(client, issue_list_data["reporter_id"])

    response = client.get(
        "/api/issues",
        headers=auth_headers(),
        params={
            "project": str(issue_list_data["project"].id),
            "q": "s",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3


def test_list_issues_search_with_unrelated_title_returns_empty_page(
    client,
    issue_list_data,
):
    authenticate_client(client, issue_list_data["reporter_id"])

    response = client.get(
        "/api/issues",
        headers=auth_headers(),
        params={
            "project": str(issue_list_data["project"].id),
            "q": "quantum banana",
        },
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["items"] == []


def test_list_issues_filters_by_assignee_uuid(client, issue_list_data):
    authenticate_client(client, issue_list_data["reporter_id"])

    response = client.get(
        "/api/issues",
        headers=auth_headers(),
        params={"assignee": str(issue_list_data["assignee_id"])},
    )

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [
        str(issue_list_data["assigned"].id)
    ]


def test_list_issues_without_authentication_returns_401(stateless_client):
    response = stateless_client.get("/api/issues")

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("params", "expected_code"),
    [
        ({"limit": 101}, "VALIDATION_ERROR"),
        ({"offset": -1}, "VALIDATION_ERROR"),
        ({"assignee": "not-a-uuid"}, "INVALID_ASSIGNEE_FILTER"),
        ({"sprint": "not-a-uuid"}, "INVALID_SPRINT_FILTER"),
        ({"status": "unknown"}, "VALIDATION_ERROR"),
    ],
)
def test_list_issues_rejects_invalid_filters(
    stateless_client,
    params,
    expected_code,
):
    authenticate_client(stateless_client)

    response = stateless_client.get(
        "/api/issues",
        headers=auth_headers(),
        params=params,
    )

    assert response.status_code == 422
    assert response.json()["code"] == expected_code


def test_patch_issue_returns_details_for_signed_in_user(stateless_client):
    user = authenticate_client(stateless_client)
    issue = make_issue(user.id)
    issue.status = IssueStatus.DONE
    issue.title = "Updated title"

    with (
        patch("app.api.issues.update_issue", return_value=issue) as update_mock,
        patch("app.api.issues.get_issue_details", return_value=issue),
    ):
        response = stateless_client.patch(
            f"/api/issues/{issue.id}",
            headers=auth_headers(),
            json={"status": "done", "title": "Updated title"},
        )

    assert response.status_code == 200
    assert response.json()["status"] == "done"
    assert response.json()["title"] == "Updated title"
    assert update_mock.call_args.kwargs["actor_id"] == user.id
    assert update_mock.call_args.kwargs["data"].title == "Updated title"


def test_patch_issue_accepts_zero_story_points(stateless_client):
    user = authenticate_client(stateless_client)
    issue = make_issue(user.id)
    issue.story_points = Decimal(0)

    with (
        patch("app.api.issues.update_issue", return_value=issue) as update_mock,
        patch("app.api.issues.get_issue_details", return_value=issue),
    ):
        response = stateless_client.patch(
            f"/api/issues/{issue.id}",
            headers=auth_headers(),
            json={"story_points": 0},
        )

    assert response.status_code == 200
    assert Decimal(response.json()["story_points"]) == Decimal(0)
    assert update_mock.call_args.kwargs["data"].story_points == Decimal(0)


def test_patch_issue_accepts_iso_issue_dates(stateless_client):
    user = authenticate_client(stateless_client)
    issue = make_issue(user.id)
    issue.start_date = date(2026, 3, 1)
    issue.due_date = date(2026, 3, 14)

    with (
        patch("app.api.issues.update_issue", return_value=issue) as update_mock,
        patch("app.api.issues.get_issue_details", return_value=issue),
    ):
        response = stateless_client.patch(
            f"/api/issues/{issue.id}",
            headers=auth_headers(),
            json={"start_date": "2026-03-01", "due_date": "2026-03-14"},
        )

    assert response.status_code == 200
    assert response.json()["start_date"] == "2026-03-01"
    assert response.json()["due_date"] == "2026-03-14"
    assert update_mock.call_args.kwargs["data"].start_date == date(2026, 3, 1)
    assert update_mock.call_args.kwargs["data"].due_date == date(2026, 3, 14)


@pytest.mark.parametrize("invalid_date", ["March 14, 2026", "2026-02-30", "2026-13-01"])
def test_patch_issue_rejects_malformed_iso_date(stateless_client, invalid_date):
    authenticate_client(stateless_client)

    with patch("app.api.issues.update_issue") as update_mock:
        response = stateless_client.patch(
            f"/api/issues/{uuid4()}",
            headers=auth_headers(),
            json={"due_date": invalid_date},
        )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    update_mock.assert_not_called()


def test_patch_issue_can_clear_one_date_and_preserve_the_other(stateless_client):
    user = authenticate_client(stateless_client)
    issue = make_issue(user.id)
    issue.start_date = None
    issue.due_date = date(2026, 3, 14)

    with (
        patch("app.api.issues.update_issue", return_value=issue) as update_mock,
        patch("app.api.issues.get_issue_details", return_value=issue),
    ):
        response = stateless_client.patch(
            f"/api/issues/{issue.id}",
            headers=auth_headers(),
            json={"start_date": None, "due_date": "2026-03-14"},
        )

    assert response.status_code == 200
    assert response.json()["start_date"] is None
    assert response.json()["due_date"] == "2026-03-14"
    assert update_mock.call_args.kwargs["data"].start_date is None
    assert update_mock.call_args.kwargs["data"].due_date == date(2026, 3, 14)


@pytest.mark.parametrize("story_points", [-0.1, -1])
def test_patch_issue_rejects_negative_story_points(stateless_client, story_points):
    authenticate_client(stateless_client)

    with patch("app.api.issues.update_issue") as update_mock:
        response = stateless_client.patch(
            f"/api/issues/{uuid4()}",
            headers=auth_headers(),
            json={"story_points": story_points},
        )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    update_mock.assert_not_called()


def test_put_issue_replaces_editable_fields(stateless_client):
    user = authenticate_client(stateless_client)
    issue = make_issue(user.id)

    with (
        patch("app.api.issues.update_issue", return_value=issue),
        patch("app.api.issues.get_issue_details", return_value=issue),
    ):
        response = stateless_client.put(
            f"/api/issues/{issue.id}",
            headers=auth_headers(),
            json={
                "type": "task",
                "title": "Replacement title",
                "description": "Replacement description",
                "status": "todo",
                "priority": "low",
                "assignee_id": None,
                "labels": [],
                "story_points": None,
                "start_date": None,
                "due_date": None,
            },
        )

    assert response.status_code == 200


def test_edit_issue_without_authentication_returns_401(stateless_client):
    response = stateless_client.patch(
        f"/api/issues/{uuid4()}",
        json={"title": "Updated title"},
    )

    assert response.status_code == 401


def test_patch_issue_for_nonexistent_id_returns_404(stateless_client):
    authenticate_client(stateless_client)

    with patch(
        "app.api.issues.update_issue",
        side_effect=IssueNotFoundError(),
    ):
        response = stateless_client.patch(
            f"/api/issues/{uuid4()}",
            headers=auth_headers(),
            json={"status": "done"},
        )

    assert response.status_code == 404
    assert response.json()["code"] == "ISSUE_NOT_FOUND"


@pytest.mark.parametrize("field", ["project_id", "parent_id"])
def test_patch_issue_rejects_immutable_ids(stateless_client, field):
    authenticate_client(stateless_client)

    with patch("app.api.issues.update_issue") as update_mock:
        response = stateless_client.patch(
            f"/api/issues/{uuid4()}",
            headers=auth_headers(),
            json={field: str(uuid4())},
        )

    assert response.status_code == 422
    assert response.json()["code"] == "IMMUTABLE_FIELD"
    update_mock.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", None),
        ("title", "  "),
        ("description", None),
        ("description", "\t "),
        ("description", ""),
        ("priority", "none"),
        ("priority", None),
        ("type", None),
    ],
)
def test_patch_issue_rejects_clearing_required_fields(stateless_client, field, value):
    authenticate_client(stateless_client)

    response = stateless_client.patch(
        f"/api/issues/{uuid4()}",
        headers=auth_headers(),
        json={field: value},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_patch_issue_requires_valid_labels(stateless_client):
    authenticate_client(stateless_client)

    response = stateless_client.patch(
        f"/api/issues/{uuid4()}",
        headers=auth_headers(),
        json={"labels": [" "]},
    )

    assert response.status_code == 422


def test_put_issue_requires_all_editable_fields(stateless_client):
    authenticate_client(stateless_client)

    response = stateless_client.put(
        f"/api/issues/{uuid4()}",
        headers=auth_headers(),
        json={"title": "Replacement title"},
    )

    assert response.status_code == 422


def test_create_issue_without_authentication_returns_401(client):
    response = client.post(
        "/api/issues",
        json={
            "project_id": str(uuid4()),
            "type": "task",
            "title": "Unauthenticated issue",
            "description": "Details",
            "priority": "low",
        },
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_code"),
    [
        (ProjectNotFoundError(), 404, "PROJECT_NOT_FOUND"),
        (ParentIssueNotFoundError(), 404, "PARENT_ISSUE_NOT_FOUND"),
        (InvalidParentIssueError(), 422, "INVALID_PARENT_ISSUE"),
        (InvalidAssigneeError(), 422, "INVALID_ASSIGNEE"),
        (
            AuthServiceUnavailableError(),
            503,
            "DEPENDENCY_UNAVAILABLE",
        ),
    ],
)
def test_create_issue_error_responses(
    client,
    error,
    expected_status,
    expected_code,
):
    authenticate_client(client)

    with (
        patch("app.api.issues.require_project_member"),
        patch(
            "app.api.issues.create_issue",
            side_effect=error,
        ),
    ):
        response = client.post(
            "/api/issues",
            headers=auth_headers(),
            json={
                "project_id": str(uuid4()),
                "type": "task",
                "title": "Test issue",
                "description": "Details",
                "priority": "low",
            },
        )

    assert response.status_code == expected_status
    assert response.json()["code"] == expected_code


def test_create_issue_with_invalid_payload_returns_422(client):
    authenticate_client(client)

    response = client.post(
        "/api/issues",
        headers=auth_headers(),
        json={
            "project_id": str(uuid4()),
            "type": "invalid",
            "title": "Test issue",
            "description": "Details",
            "priority": "low",
        },
    )

    assert response.status_code == 422


def test_create_issue_rejects_negative_story_points(stateless_client):
    authenticate_client(stateless_client)

    response = stateless_client.post(
        "/api/issues",
        headers=auth_headers(),
        json={
            "project_id": str(uuid4()),
            "type": "task",
            "title": "Negative estimate",
            "description": "Details",
            "priority": "low",
            "story_points": -1,
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_create_issue_rejects_start_date_after_due_date(stateless_client):
    authenticate_client(stateless_client)

    response = stateless_client.post(
        "/api/issues",
        headers=auth_headers(),
        json={
            "project_id": str(uuid4()),
            "type": "task",
            "title": "Invalid date range",
            "description": "Details",
            "priority": "low",
            "start_date": "2026-03-15",
            "due_date": "2026-03-14",
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_create_issue_allows_equal_leap_day_dates(stateless_client):
    user = authenticate_client(stateless_client)
    issue = make_issue(user.id)
    issue.start_date = date(2024, 2, 29)
    issue.due_date = date(2024, 2, 29)

    with (
        patch("app.api.issues.require_project_member"),
        patch("app.api.issues.create_issue", return_value=issue) as create_mock,
    ):
        response = stateless_client.post(
            "/api/issues",
            headers=auth_headers(),
            json={
                "project_id": str(issue.project_id),
                "type": "task",
                "title": "Leap day work",
                "description": "Details",
                "priority": "low",
                "start_date": "2024-02-29",
                "due_date": "2024-02-29",
            },
        )

    assert response.status_code == 201
    assert response.json()["start_date"] == "2024-02-29"
    assert response.json()["due_date"] == "2024-02-29"
    assert create_mock.call_args.kwargs["data"].start_date == date(2024, 2, 29)
    assert create_mock.call_args.kwargs["data"].due_date == date(2024, 2, 29)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", None),
        ("title", ""),
        ("title", "  "),
        ("description", None),
        ("description", ""),
        ("description", " \t"),
        ("type", None),
        ("type", "invalid"),
        ("priority", None),
        ("priority", "none"),
        ("priority", "invalid"),
    ],
)
def test_create_requires_valid_fields(stateless_client, field, value):
    authenticate_client(stateless_client)
    data = {
        "project_id": str(uuid4()),
        "title": "Valid title",
        "description": "Valid description",
        "type": "task",
        "priority": "low",
    }
    if value is None:
        del data[field]
    else:
        data[field] = value
    response = stateless_client.post("/api/issues", json=data)
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert response.json()["details"]["errors"][0]["field"] == f"body.{field}"
