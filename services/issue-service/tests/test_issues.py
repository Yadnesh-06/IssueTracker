
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from app.main import app
from app.models import IssuePriority, IssueStatus, IssueType
from app.services.auth_client import AuthServiceUnavailableError
from app.services.issue_service import (
    InvalidAssigneeError,
    InvalidParentIssueError,
    ParentIssueNotFoundError,
    ProjectNotFoundError,
)
from common.auth import CurrentUser, get_current_user


def authenticate_client(client):
    user = CurrentUser(
        id=uuid4(),
        username="issue_test_user",
    )
    app.dependency_overrides[get_current_user] = lambda: user
    return user


def auth_headers():
    return {"Authorization": "Bearer test-access-token"}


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
        labels=[],
        story_points=Decimal(3),
        start_date=None,
        due_date=None,
        rank="000000000001",
        created_at=now,
        updated_at=now,
    )


def test_create_issue_returns_201(client):
    user = authenticate_client(client)
    issue = make_issue(user.id)

    with patch(
        "app.api.issues.create_issue",
        return_value=issue,
    ) as create_issue_mock:
        response = client.post(
            "/api/issues",
            headers=auth_headers(),
            json={
                "project_id": str(issue.project_id),
                "type": "task",
                "title": "Test issue",
            },
        )

    assert response.status_code == 201
    assert response.json()["key"] == "TEST-1"
    assert response.json()["number"] == 1

    create_issue_mock.assert_called_once()
    assert (
        create_issue_mock.call_args.kwargs["access_token"]
        == "test-access-token"
    )
    assert (
        create_issue_mock.call_args.kwargs["reporter_id"]
        == user.id
    )


def test_create_issue_without_authentication_returns_401(client):
    response = client.post(
        "/api/issues",
        json={
            "project_id": str(uuid4()),
            "type": "task",
            "title": "Unauthenticated issue",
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
            "AUTH_SERVICE_UNAVAILABLE",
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

    with patch(
        "app.api.issues.create_issue",
        side_effect=error,
    ):
        response = client.post(
            "/api/issues",
            headers=auth_headers(),
            json={
                "project_id": str(uuid4()),
                "type": "task",
                "title": "Test issue",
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
        },
    )

    assert response.status_code == 422
