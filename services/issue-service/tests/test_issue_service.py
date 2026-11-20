
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.models import IssuePriority, IssueStatus, IssueType, Project
from app.schemas.issue import IssueCreate, IssueResponse
from app.services.auth_client import AuthServiceUnavailableError
from app.services.issue_service import (
    InvalidAssigneeError,
    ParentIssueNotFoundError,
    ProjectNotFoundError,
    create_issue,
    get_issue_details,
)


@pytest.fixture
def setup_issue_creation():
    project_id = uuid4()
    reporter_id = uuid4()

    project = SimpleNamespace(
        id=project_id,
        key="TEST",
    )

    db = SimpleNamespace()
    db.get = lambda model, entity_id: (
        project if model is Project else None
    )
    db.scalars = lambda query: SimpleNamespace(
        all=list
    )
    db.flush = lambda: None
    db.commit = lambda: None
    db.rollback = lambda: None
    db.refresh = lambda issue: None

    data = IssueCreate(
        project_id=project_id,
        type=IssueType.TASK,
        title="Test issue",
    )

    return db, data, reporter_id, project_id


def test_create_issue_success(setup_issue_creation):
    db, data, reporter_id, project_id = setup_issue_creation

    with (
        patch(
            "app.services.issue_service.allocate_issue_number",
            return_value=("TEST", 1),
        ),
        patch(
            "app.services.issue_service.add_issue",
            side_effect=lambda db, issue: setattr(
                issue, "id", uuid4()
            ),
        ),
        patch(
            "app.services.issue_service.add_outbox_event"
        ) as add_event,
        patch("app.services.issue_service.validate_assignee"),
        patch.object(db, "commit") as commit,
    ):
        issue = create_issue(
            db=db,
            data=data,
            reporter_id=reporter_id,
            access_token="test-token",
            request_id="test-request",
        )

    assert issue.key == "TEST-1"
    assert issue.number == 1
    assert issue.project_id == project_id
    assert issue.reporter_id == reporter_id
    assert issue.type == IssueType.TASK

    commit.assert_called_once()
    add_event.assert_called_once()


def test_create_issue_allocates_sequential_numbers(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation

    with (
        patch(
            "app.services.issue_service.allocate_issue_number",
            side_effect=[("TEST", 1), ("TEST", 2)],
        ),
        patch(
            "app.services.issue_service.add_issue",
            side_effect=lambda db, issue: setattr(
                issue, "id", uuid4()
            ),
        ),
        patch("app.services.issue_service.add_outbox_event"),
    ):
        first = create_issue(
            db, data, reporter_id, "test-token"
        )
        second = create_issue(
            db, data, reporter_id, "test-token"
        )

    assert first.key == "TEST-1"
    assert second.key == "TEST-2"


def test_create_issue_for_nonexistent_project(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation
    db.get = lambda model, entity_id: None

    with pytest.raises(ProjectNotFoundError):
        create_issue(db, data, reporter_id, "test-token")


def test_create_issue_with_nonexistent_parent(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation

    data = data.model_copy(
        update={"parent_id": uuid4()}
    )

    with pytest.raises(ParentIssueNotFoundError):
        create_issue(db, data, reporter_id, "test-token")


def test_create_issue_with_invalid_assignee(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation

    data = data.model_copy(
        update={"assignee_id": uuid4()}
    )

    with (
        patch(
            "app.services.issue_service.validate_assignee",
            return_value=False,
        ),
        pytest.raises(InvalidAssigneeError),
    ):
        create_issue(db, data, reporter_id, "test-token")


def test_create_issue_rolls_back_when_auth_unavailable(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation

    with (
        patch(
            "app.services.issue_service.validate_assignee",
            side_effect=AuthServiceUnavailableError(),
        ),
        patch.object(db, "rollback") as rollback,
        pytest.raises(AuthServiceUnavailableError),
    ):
        data = data.model_copy(
            update={"assignee_id": uuid4()}
        )
        create_issue(db, data, reporter_id, "test-token")

    rollback.assert_called_once()


def test_get_issue_details_includes_parent_key_and_subtasks():
    now = datetime.now(UTC)
    parent_id = uuid4()
    issue = IssueResponse(
        id=uuid4(),
        project_id=uuid4(),
        number=2,
        key="TEST-2",
        type=IssueType.TASK,
        title="Child issue",
        description="Details",
        status=IssueStatus.IN_PROGRESS,
        priority=IssuePriority.HIGH,
        reporter_id=uuid4(),
        assignee_id=None,
        parent_id=parent_id,
        labels=["backend"],
        story_points=None,
        start_date=None,
        due_date=None,
        rank="a1",
        created_at=now,
        updated_at=now,
    )
    subtask = SimpleNamespace(
        id=uuid4(),
        key="TEST-3",
        title="Nested detail",
        status=IssueStatus.TODO,
        assignee_id=None,
        type=IssueType.TASK,
    )
    db = SimpleNamespace()

    with (
        patch(
            "app.services.issue_service.get_issue_by_id",
            side_effect=[issue, SimpleNamespace(key="TEST-1")],
        ),
        patch(
            "app.services.issue_service.get_issue_subtasks",
            return_value=[subtask],
        ),
    ):
        details = get_issue_details(db, issue.id)

    assert details is not None
    assert details.parent_key == "TEST-1"
    assert details.subtasks[0].key == "TEST-3"
    assert details.id == issue.id
    assert details.project_id == issue.project_id


def test_get_issue_details_returns_none_for_missing_issue():
    with patch(
        "app.services.issue_service.get_issue_by_id",
        return_value=None,
    ):
        assert get_issue_details(SimpleNamespace(), uuid4()) is None
