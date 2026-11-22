from concurrent.futures import ThreadPoolExecutor, TimeoutError
from threading import Event
from uuid import uuid4

import pytest
from app.models import DeletedIssue, TimelineEntry
from app.services.timeline_service import process_issue_event
from common.events import build_event
from sqlalchemy import delete, select
from sqlalchemy.orm import Session


@pytest.fixture
def replay_context():
    from app.core.database import engine

    if engine is None:
        pytest.skip("TEST_ACTIVITY_DATABASE_URL is not configured")

    issue_id = uuid4()
    try:
        yield engine, issue_id
    finally:
        with Session(engine) as cleanup, cleanup.begin():
            cleanup.execute(delete(TimelineEntry).where(TimelineEntry.issue_id == issue_id))
            cleanup.execute(delete(DeletedIssue).where(DeletedIssue.issue_id == issue_id))


def issue_events(issue_id, actor_id):
    payload = {"issue_id": str(issue_id), "actor_id": str(actor_id)}
    return (
        build_event("issue.created", {**payload, "key": "TEST-1", "type": "task", "title": "Test"}),
        build_event("issue.updated", {**payload, "changes": [
            {"field": "status", "from": "todo", "to": "done"},
        ]}),
        build_event("issue.deleted", payload),
    )


def process(session, event):
    process_issue_event(session, event.event_id, event.type, event.occurred_at, event.payload)


@pytest.mark.parametrize("delete_first", [True, False])
def test_concurrent_delete_and_update_leave_no_history(replay_context, delete_first):
    replay_engine, issue_id = replay_context
    actor_id = uuid4()
    created, updated, deleted = issue_events(issue_id, actor_id)
    with Session(replay_engine) as session, session.begin():
        process(session, created)
        session.add(TimelineEntry(issue_id=issue_id, actor_id=actor_id, entry_type="comment"))

    first, second = (deleted, updated) if delete_first else (updated, deleted)
    started = Event()

    def deliver_second():
        with Session(replay_engine) as session, session.begin():
            started.set()
            process(session, second)

    with ThreadPoolExecutor() as executor:
        with Session(replay_engine) as session, session.begin():
            process(session, first)
            pending = executor.submit(deliver_second)
            assert started.wait(timeout=5)
            with pytest.raises(TimeoutError):
                pending.result(timeout=0.15)
        pending.result(timeout=5)

    for event in (created, updated, deleted, created, updated):
        with Session(replay_engine) as session, session.begin():
            process(session, event)

    with Session(replay_engine) as session:
        assert session.get(DeletedIssue, issue_id) is not None
        assert list(session.scalars(select(TimelineEntry).filter_by(issue_id=issue_id))) == []


def test_rollback_releases_lock_and_retry_deduplicates(replay_context):
    replay_engine, issue_id = replay_context
    actor_id = uuid4()
    created, updated, deleted = issue_events(issue_id, actor_id)
    with Session(replay_engine) as session, session.begin():
        process(session, created)
        session.add(TimelineEntry(issue_id=issue_id, actor_id=actor_id, entry_type="worklog"))

    with Session(replay_engine) as session:
        process(session, deleted)
        session.rollback()
        assert session.get(DeletedIssue, issue_id) is None
        process(session, updated)
        session.rollback()

    for event in (updated, updated, created):
        with Session(replay_engine) as session, session.begin():
            process(session, event)

    with Session(replay_engine) as session:
        entries = session.scalars(select(TimelineEntry).filter_by(issue_id=issue_id))
        assert sorted(entry.entry_type for entry in entries) == ["created", "status_changed", "worklog"]
