import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session

from app.models.watcher import Watcher
from app.services.watcher_service import (
    is_user_watching,
    list_issue_watchers,
    unwatch_issue,
    watch_issue,
)


@pytest.fixture
def watcher_context():
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        pytest.skip("DATABASE_URL is not configured")

    engine = create_engine(database_url)

    issue_id = uuid4()
    user_id = uuid4()

    try:
        with Session(engine) as session:
            yield session, issue_id, user_id
    finally:
        # Remove only records belonging to this test.
        with Session(engine) as cleanup_session:
            cleanup_session.execute(
                delete(Watcher).where(
                    Watcher.issue_id == issue_id
                )
            )
            cleanup_session.commit()

        engine.dispose()


def test_watch_issue(watcher_context):
    session, issue_id, user_id = watcher_context

    watch_issue(session, issue_id, user_id)

    assert is_user_watching(session, issue_id, user_id)
    assert list_issue_watchers(session, issue_id) == [user_id]


def test_watch_issue_twice(watcher_context):
    session, issue_id, user_id = watcher_context

    watch_issue(session, issue_id, user_id)
    watch_issue(session, issue_id, user_id)

    watchers = list_issue_watchers(session, issue_id)

    assert watchers == [user_id]


def test_unwatch_issue(watcher_context):
    session, issue_id, user_id = watcher_context

    watch_issue(session, issue_id, user_id)
    unwatch_issue(session, issue_id, user_id)

    assert not is_user_watching(session, issue_id, user_id)
    assert list_issue_watchers(session, issue_id) == []


def test_unwatch_issue_twice(watcher_context):
    session, issue_id, user_id = watcher_context

    watch_issue(session, issue_id, user_id)
    unwatch_issue(session, issue_id, user_id)
    unwatch_issue(session, issue_id, user_id)

    assert not is_user_watching(session, issue_id, user_id)
