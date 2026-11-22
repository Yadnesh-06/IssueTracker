
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from app.models import (
    Issue,
    IssuePriority,
    IssueStatus,
    IssueType,
    OutboxEvent,
    Project,
)
from app.schemas.issue import IssueCreate, IssuePatch, IssueResponse
from app.services.auth_client import AuthServiceUnavailableError
from app.services.issue_service import (
    InvalidAssigneeError,
    InvalidIssueUpdateError,
    IssueHasSubtasksError,
    IssueNotReporterError,
    ParentIssueNotFoundError,
    ProjectNotFoundError,
    create_issue,
    delete_issue,
    get_issue_details,
    update_issue,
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
        description="Details",
        priority="low",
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
        patch("app.services.issue_service.validate_active_user"),
        patch.object(db, "commit") as commit,
    ):
        issue = create_issue(
            db=db,
            data=data,
            reporter_id=reporter_id,
            request_id="test-request",
        )

    assert issue.key == "TEST-1"
    assert issue.number == 1
    assert issue.project_id == project_id
    assert issue.reporter_id == reporter_id
    assert issue.type == IssueType.TASK

    commit.assert_called_once()
    add_event.assert_called_once()
    outbox_event = add_event.call_args.args[1]
    assert outbox_event.type == "issue.created"
    assert outbox_event.payload["type"] == "issue.created"
    assert outbox_event.payload["payload"]["actor_id"] == str(reporter_id)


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
            db, data, reporter_id
        )
        second = create_issue(
            db, data, reporter_id
        )

    assert first.key == "TEST-1"
    assert second.key == "TEST-2"


def test_create_issue_for_nonexistent_project(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation
    db.get = lambda model, entity_id: None

    with pytest.raises(ProjectNotFoundError):
        create_issue(db, data, reporter_id)


def test_create_issue_with_nonexistent_parent(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation

    data = data.model_copy(
        update={"parent_id": uuid4()}
    )

    with pytest.raises(ParentIssueNotFoundError):
        create_issue(db, data, reporter_id)


def test_create_issue_with_invalid_assignee(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation

    data = data.model_copy(
        update={"assignee_id": uuid4()}
    )

    with (
        patch(
            "app.services.issue_service.validate_active_user",
            return_value=False,
        ),
        pytest.raises(InvalidAssigneeError),
    ):
        create_issue(db, data, reporter_id)


def test_create_issue_rolls_back_when_auth_unavailable(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation

    with (
        patch(
            "app.services.issue_service.validate_active_user",
            side_effect=AuthServiceUnavailableError(),
        ),
        patch.object(db, "rollback") as rollback,
        pytest.raises(AuthServiceUnavailableError),
    ):
        data = data.model_copy(
            update={"assignee_id": uuid4()}
        )
        create_issue(db, data, reporter_id)

    rollback.assert_called_once()


def test_create_issue_rolls_back_when_outbox_insert_fails(
    setup_issue_creation,
):
    db, data, reporter_id, _ = setup_issue_creation

    with (
        patch(
            "app.services.issue_service.allocate_issue_number",
            return_value=("TEST", 1),
        ),
        patch(
            "app.services.issue_service.add_issue",
            side_effect=lambda session, issue: setattr(issue, "id", uuid4()),
        ),
        patch(
            "app.services.issue_service.add_outbox_event",
            side_effect=RuntimeError("outbox write failed"),
        ),
        patch.object(db, "rollback") as rollback,
        patch.object(db, "commit") as commit,
        pytest.raises(RuntimeError, match="outbox write failed"),
    ):
        create_issue(db, data, reporter_id)

    rollback.assert_called_once()
    commit.assert_not_called()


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
        priority=IssuePriority.MEDIUM,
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
        patch(
            "app.services.issue_service.get_issue_links",
            return_value=[],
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


def create_persisted_issue(db_session, status=IssueStatus.TODO):
    suffix = "".join(
        chr(ord("A") + int(char, 16))
        for char in uuid4().hex[:6]
    )
    project = Project(
        key=f"P{suffix}",
        name="Issue update test project",
        issue_counter=1,
    )
    db_session.add(project)
    db_session.flush()

    issue = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type=IssueType.TASK,
        title="Original title",
        description="Original description",
        status=status,
        priority=IssuePriority.NONE,
        reporter_id=uuid4(),
        labels=["original"],
        rank="a0",
    )
    db_session.add(issue)
    db_session.flush()
    db_session.commit()
    return issue


def test_update_issue_persists_changes_and_writes_event(db_session):
    issue = create_persisted_issue(db_session)
    actor_id = uuid4()
    assignee_id = uuid4()

    with patch(
        "app.services.issue_service.validate_active_user",
        return_value=True,
    ):
        updated = update_issue(
            db_session,
            issue.id,
            IssuePatch(
                type=IssueType.STORY,
                title="Updated title",
                status=IssueStatus.DONE,
                description="New description",
                priority=IssuePriority.HIGH,
                assignee_id=assignee_id,
                labels=[" Bug ", "backend", "bug"],
                story_points=Decimal("3.5"),
                start_date=date(2026, 3, 1),
                due_date=date(2026, 3, 14),
            ),
            actor_id=actor_id,
            request_id="update-request",
        )

    event = (
        db_session.query(OutboxEvent)
        .filter_by(type="issue.updated")
        .one()
    )
    payload = event.payload["payload"]

    assert updated.title == "Updated title"
    assert updated.type == IssueType.STORY
    assert updated.status == IssueStatus.DONE
    assert updated.priority == IssuePriority.HIGH
    assert updated.labels == ["backend", "bug"]
    assert updated.assignee_id == assignee_id
    assert payload["issue_id"] == str(issue.id)
    assert payload["project_id"] == str(issue.project_id)
    assert payload["actor_id"] == str(actor_id)
    assert payload["changes"] == [
        {"field": "type", "from": "task", "to": "story"},
        {"field": "title", "from": "Original title", "to": "Updated title"},
        {"field": "description", "from": None, "to": None},
        {"field": "status", "from": "todo", "to": "done"},
        {"field": "priority", "from": "none", "to": "high"},
        {"field": "assignee_id", "from": None, "to": str(assignee_id)},
        {"field": "labels", "from": ["original"], "to": ["backend", "bug"]},
        {"field": "story_points", "from": None, "to": "3.5"},
        {"field": "start_date", "from": None, "to": "2026-03-01"},
        {"field": "due_date", "from": None, "to": "2026-03-14"},
    ]
    assert event.payload["meta"]["request_id"] == "update-request"


def test_update_issue_supports_every_status_transition(db_session):
    issue = create_persisted_issue(db_session)
    actor_id = uuid4()

    for old_status in IssueStatus:
        for new_status in IssueStatus:
            if old_status == new_status:
                continue

            issue.status = old_status
            db_session.flush()
            updated = update_issue(
                db_session,
                issue.id,
                IssuePatch(status=new_status),
                actor_id=actor_id,
            )

            assert updated.status == new_status


def test_update_issue_noop_does_not_write_event_or_change_timestamp(
    db_session,
):
    issue = create_persisted_issue(db_session)
    original_updated_at = issue.updated_at

    updated = update_issue(
        db_session,
        issue.id,
        IssuePatch(title=issue.title),
        actor_id=uuid4(),
    )

    event_count = (
        db_session.query(OutboxEvent)
        .filter_by(type="issue.updated")
        .count()
    )
    assert updated.updated_at == original_updated_at
    assert event_count == 0


def test_update_issue_rolls_back_issue_when_event_write_fails(db_session):
    issue = create_persisted_issue(db_session)
    issue_id = issue.id

    with (
        patch(
            "app.services.issue_service.add_outbox_event",
            side_effect=RuntimeError("outbox write failed"),
        ),
        pytest.raises(RuntimeError, match="outbox write failed"),
    ):
        update_issue(
            db_session,
            issue_id,
            IssuePatch(title="Should roll back"),
            actor_id=uuid4(),
        )

    db_session.expire_all()
    persisted_issue = db_session.get(Issue, issue_id)
    assert persisted_issue is not None
    assert persisted_issue.title == "Original title"
    assert (
        db_session.query(OutboxEvent)
        .filter_by(type="issue.updated")
        .count()
        == 0
    )


def test_update_issue_rejects_invalid_date_range_without_persisting(
    db_session,
):
    issue = create_persisted_issue(db_session)
    issue.start_date = datetime(2026, 1, 10).date()
    issue.due_date = datetime(2026, 1, 20).date()
    db_session.flush()
    db_session.commit()

    with pytest.raises(InvalidIssueUpdateError):
        update_issue(
            db_session,
            issue.id,
            IssuePatch(start_date=datetime(2026, 1, 21).date()),
            actor_id=uuid4(),
        )

    db_session.expire_all()
    persisted_issue = db_session.get(Issue, issue.id)
    assert persisted_issue is not None
    assert persisted_issue.start_date == datetime(2026, 1, 10).date()
    assert (
        db_session.query(OutboxEvent)
        .filter_by(type="issue.updated")
        .count()
        == 0
    )


def test_update_issue_rejects_invalid_assignee_without_persisting(
    db_session,
):
    issue = create_persisted_issue(db_session)

    with (
        patch(
            "app.services.issue_service.validate_active_user",
            return_value=False,
        ),
        pytest.raises(InvalidAssigneeError),
    ):
        update_issue(
            db_session,
            issue.id,
            IssuePatch(assignee_id=uuid4()),
            actor_id=uuid4(),
        )

    db_session.expire_all()
    persisted_issue = db_session.get(Issue, issue.id)
    assert persisted_issue is not None
    assert persisted_issue.assignee_id is None
    assert (
        db_session.query(OutboxEvent)
        .filter_by(type="issue.updated")
        .count()
        == 0
    )


def test_delete_issue_writes_event_and_deletes_atomically(db_session):
    issue = create_persisted_issue(db_session)
    issue_id = issue.id
    project_id = issue.project_id
    issue_key = issue.key
    actor_id = issue.reporter_id

    delete_issue(
        db_session,
        issue_id,
        actor_id=actor_id,
        request_id="delete-request",
    )

    db_session.expire_all()
    assert db_session.get(Issue, issue_id) is None
    event = db_session.query(OutboxEvent).filter_by(type="issue.deleted").one()
    assert event.payload["event_id"] == str(event.event_id)
    assert event.payload["type"] == "issue.deleted"
    assert event.payload["payload"] == {
        "issue_id": str(issue_id),
        "project_id": str(project_id),
        "key": issue_key,
        "actor_id": str(actor_id),
    }
    assert event.payload["meta"]["request_id"] == "delete-request"
    assert event.published_at is None


def test_delete_issue_rejects_non_reporter_without_writing_event(db_session):
    issue = create_persisted_issue(db_session)

    with pytest.raises(IssueNotReporterError):
        delete_issue(db_session, issue.id, actor_id=uuid4())

    db_session.expire_all()
    assert db_session.get(Issue, issue.id) is not None
    assert db_session.query(OutboxEvent).filter_by(type="issue.deleted").count() == 0


def test_delete_issue_rejects_parent_with_subtasks(db_session):
    parent = create_persisted_issue(db_session)
    child = Issue(
        project_id=parent.project_id,
        number=2,
        key=f"{parent.key.rsplit('-', 1)[0]}-2",
        type=IssueType.TASK,
        title="Subtask",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=parent.reporter_id,
        parent_id=parent.id,
        rank="a1",
    )
    db_session.add(child)
    db_session.flush()

    with pytest.raises(IssueHasSubtasksError):
        delete_issue(db_session, parent.id, actor_id=parent.reporter_id)

    db_session.expire_all()
    assert db_session.get(Issue, parent.id) is not None
    assert db_session.query(OutboxEvent).filter_by(type="issue.deleted").count() == 0


def test_delete_issue_rolls_back_when_outbox_insert_fails(db_session):
    issue = create_persisted_issue(db_session)

    with (
        patch(
            "app.services.issue_service.add_outbox_event",
            side_effect=RuntimeError("outbox write failed"),
        ),
        pytest.raises(RuntimeError, match="outbox write failed"),
    ):
        delete_issue(db_session, issue.id, actor_id=issue.reporter_id)

    db_session.expire_all()
    assert db_session.get(Issue, issue.id) is not None
    assert db_session.query(OutboxEvent).filter_by(type="issue.deleted").count() == 0


def test_create_issue_link_stores_sorted_uuids(db_session):
    from app.models import IssueLink, IssueLinkType
    from app.services.issue_service import create_issue_link

    project = Project(
        key="P" + "".join(chr(ord("A") + int(char, 16)) for char in uuid4().hex[:6]),
        name="Issue Link Test",
        issue_counter=2,
    )
    db_session.add(project)
    db_session.flush()

    first = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type=IssueType.TASK,
        title="First issue",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=uuid4(),
        rank="a0",
    )
    second = Issue(
        project_id=project.id,
        number=2,
        key=f"{project.key}-2",
        type=IssueType.TASK,
        title="Second issue",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=uuid4(),
        rank="a1",
    )
    db_session.add_all([first, second])
    db_session.flush()

    create_issue_link(
        db_session,
        second.id,
        first.id,
        IssueLinkType.RELATES_TO,
    )

    link = db_session.query(IssueLink).one()

    assert link.issue_id == min(first.id, second.id)
    assert link.linked_issue_id == max(first.id, second.id)


def test_create_issue_link_rejects_reverse_duplicate(db_session):
    from app.models import IssueLinkType
    from app.services.issue_service import (
        DuplicateIssueLinkError,
        create_issue_link,
    )

    project = Project(
        key="P" + "".join(chr(ord("A") + int(char, 16)) for char in uuid4().hex[:6]),
        name="Duplicate Link Test",
        issue_counter=2,
    )
    db_session.add(project)
    db_session.flush()

    first = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type=IssueType.TASK,
        title="First issue",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=uuid4(),
        rank="a0",
    )
    second = Issue(
        project_id=project.id,
        number=2,
        key=f"{project.key}-2",
        type=IssueType.TASK,
        title="Second issue",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=uuid4(),
        rank="a1",
    )
    db_session.add_all([first, second])
    db_session.flush()

    create_issue_link(
        db_session,
        first.id,
        second.id,
        IssueLinkType.RELATES_TO,
    )

    with pytest.raises(DuplicateIssueLinkError):
        create_issue_link(
            db_session,
            second.id,
            first.id,
            IssueLinkType.RELATES_TO,
        )


def test_issue_link_type_only_supports_relates_to():
    from app.models import IssueLinkType

    assert list(IssueLinkType) == [IssueLinkType.RELATES_TO]
