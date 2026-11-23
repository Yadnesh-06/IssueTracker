
import uuid

from app.models import (
    Issue,
    IssueLink,
    IssueLinkType,
    IssuePriority,
    IssueStatus,
    IssueType,
    OutboxEvent,
    Project,
)
from app.repositories.issue_repository import (
    add_issue,
    add_outbox_event,
    allocate_issue_number,
    get_issue_by_id,
    get_issue_links,
    get_issue_subtasks,
)
from common.events import build_event
from sqlalchemy import event as sqlalchemy_event
from sqlalchemy.orm import Session


def create_project(db_session: Session) -> Project:
    suffix = "".join(
        chr(ord("A") + int(char, 16))
        for char in uuid.uuid4().hex[:6]
    )

    project = Project(
        key=f"P{suffix}",
        name="Repository Test Project",
        issue_counter=0,
    )
    db_session.add(project)
    db_session.flush()

    return project


def test_allocate_first_issue_number(db_session):
    project = create_project(db_session)

    result = allocate_issue_number(db_session, project.id)

    assert result == (project.key, 1)


def test_allocate_sequential_issue_numbers(db_session):
    project = create_project(db_session)

    first = allocate_issue_number(db_session, project.id)
    second = allocate_issue_number(db_session, project.id)

    assert first == (project.key, 1)
    assert second == (project.key, 2)


def test_allocate_issue_number_for_nonexistent_project(db_session):
    result = allocate_issue_number(db_session, uuid.uuid4())

    assert result is None


def test_add_and_get_issue(db_session):
    project = create_project(db_session)

    issue = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type=IssueType.TASK,
        title="Repository test issue",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=uuid.uuid4(),
        rank="a0",
    )

    add_issue(db_session, issue)
    db_session.flush()

    retrieved_issue = get_issue_by_id(db_session, issue.id)

    assert retrieved_issue is not None
    assert retrieved_issue.key == issue.key
    assert retrieved_issue.title == issue.title


def test_get_issue_subtasks_returns_children_in_key_order(db_session):
    project = create_project(db_session)
    parent = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type=IssueType.STORY,
        title="Parent issue",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=uuid.uuid4(),
        rank="a0",
    )
    db_session.add(parent)
    db_session.flush()

    later = Issue(
        project_id=project.id,
        number=3,
        key=f"{project.key}-3",
        type=IssueType.TASK,
        title="Later subtask",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=uuid.uuid4(),
        parent_id=parent.id,
        rank="a2",
    )
    earlier = Issue(
        project_id=project.id,
        number=2,
        key=f"{project.key}-2",
        type=IssueType.TASK,
        title="Earlier subtask",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=uuid.uuid4(),
        parent_id=parent.id,
        rank="a1",
    )
    db_session.add_all([later, earlier])
    db_session.flush()

    subtasks = get_issue_subtasks(db_session, parent.id)

    assert [subtask.key for subtask in subtasks] == [earlier.key, later.key]


def test_add_outbox_event(db_session):
    event_envelope = build_event(
        type="issue.created",
        payload={"issue_id": str(uuid.uuid4())},
    )

    event = OutboxEvent(
        event_id=event_envelope.event_id,
        type=event_envelope.type,
        payload=event_envelope.model_dump(mode="json"),
    )

    add_outbox_event(db_session, event)
    db_session.flush()

    saved_event = db_session.get(OutboxEvent, event.id)

    assert saved_event is not None
    assert saved_event.event_id == event_envelope.event_id
    assert saved_event.type == "issue.created"
    assert saved_event.payload["version"] == 1
    assert saved_event.payload["payload"]["issue_id"] == (
        event_envelope.payload["issue_id"]
    )


def test_repository_operations_do_not_commit(db_session):
    project = create_project(db_session)
    committed = False

    def track_commit(session: Session) -> None:
        nonlocal committed
        committed = True

    sqlalchemy_event.listen(db_session, "after_commit", track_commit)

    try:
        allocate_issue_number(db_session, project.id)

        assert not committed
    finally:
        sqlalchemy_event.remove(db_session, "after_commit", track_commit)


def test_get_issue_links_is_symmetric(db_session):
    project = create_project(db_session)
    reporter_id = uuid.uuid4()

    first = Issue(
        project_id=project.id,
        number=1,
        key=f"{project.key}-1",
        type=IssueType.TASK,
        title="First issue",
        status=IssueStatus.TODO,
        priority=IssuePriority.NONE,
        reporter_id=reporter_id,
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
        reporter_id=reporter_id,
        rank="a1",
    )
    db_session.add_all([first, second])
    db_session.flush()

    db_session.add(
        IssueLink(
            issue_id=min(first.id, second.id),
            linked_issue_id=max(first.id, second.id),
            link_type=IssueLinkType.RELATES_TO,
        )
    )
    db_session.flush()

    first_links = get_issue_links(db_session, first.id)
    second_links = get_issue_links(db_session, second.id)

    assert len(first_links) == 1
    assert len(second_links) == 1
    assert first_links[0]["linked_issue_id"] == second.id
    assert second_links[0]["linked_issue_id"] == first.id
    assert first_links[0]["link_type"] == "relates_to"
    assert second_links[0]["link_type"] == "relates_to"
