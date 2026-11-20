import os
from uuid import uuid4

import pytest
from app.models.watcher import Watcher
from app.repositories.watcher_repository import get_watchers
from app.services.watcher_event_handler import handle_watcher_event
from common.events import build_event
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session


@pytest.fixture
def watcher_context():
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        pytest.skip("DATABASE_URL is not configured")

    engine = create_engine(database_url)
    issue_id = uuid4()

    try:
        with Session(engine) as session:
            yield session, issue_id
    finally:
        with Session(engine) as cleanup_session:
            cleanup_session.execute(delete(Watcher).where(Watcher.issue_id == issue_id))
            cleanup_session.commit()

        engine.dispose()


def process_event(session, event):
    try:
        handle_watcher_event(session, event)
        session.commit()
    except Exception:
        session.rollback()
        raise


def test_issue_created_adds_reporter_and_assignee(watcher_context):
    session, issue_id = watcher_context
    reporter_id = uuid4()
    assignee_id = uuid4()

    event = build_event(
        type="issue.created",
        payload={
            "issue_id": str(issue_id),
            "reporter_id": str(reporter_id),
            "assignee_id": str(assignee_id),
        },
    )

    process_event(session, event)

    assert set(get_watchers(session, issue_id)) == {
        reporter_id,
        assignee_id,
    }


def test_issue_created_without_assignee(watcher_context):
    session, issue_id = watcher_context
    reporter_id = uuid4()

    event = build_event(
        type="issue.created",
        payload={
            "issue_id": str(issue_id),
            "reporter_id": str(reporter_id),
            "assignee_id": None,
        },
    )

    process_event(session, event)

    assert get_watchers(session, issue_id) == [reporter_id]


def test_reporter_and_assignee_are_same_user(watcher_context):
    session, issue_id = watcher_context
    user_id = uuid4()

    event = build_event(
        type="issue.created",
        payload={
            "issue_id": str(issue_id),
            "reporter_id": str(user_id),
            "assignee_id": str(user_id),
        },
    )

    process_event(session, event)

    assert get_watchers(session, issue_id) == [user_id]


def test_issue_updated_adds_new_assignee(watcher_context):
    session, issue_id = watcher_context
    new_assignee_id = uuid4()

    event = build_event(
        type="issue.updated",
        payload={
            "issue_id": str(issue_id),
            "changes": [
                {
                    "field": "assignee_id",
                    "from": None,
                    "to": str(new_assignee_id),
                }
            ],
        },
    )

    process_event(session, event)

    assert get_watchers(session, issue_id) == [new_assignee_id]


def test_issue_unassigned_does_not_add_watcher(watcher_context):
    session, issue_id = watcher_context

    event = build_event(
        type="issue.updated",
        payload={
            "issue_id": str(issue_id),
            "changes": [
                {
                    "field": "assignee_id",
                    "from": str(uuid4()),
                    "to": None,
                }
            ],
        },
    )

    process_event(session, event)

    assert get_watchers(session, issue_id) == []


def test_same_event_twice_is_idempotent(watcher_context):
    session, issue_id = watcher_context
    reporter_id = uuid4()
    assignee_id = uuid4()

    event = build_event(
        type="issue.created",
        payload={
            "issue_id": str(issue_id),
            "reporter_id": str(reporter_id),
            "assignee_id": str(assignee_id),
        },
    )

    process_event(session, event)
    process_event(session, event)

    assert set(get_watchers(session, issue_id)) == {
        reporter_id,
        assignee_id,
    }
