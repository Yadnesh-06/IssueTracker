from datetime import UTC
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.services.comment_service import (
    CommentNotFoundError,
    CommentNotOwnedError,
    create_comment,
    delete_comment,
    update_comment,
)


def test_create_comment_persists_author_and_body():
    session = MagicMock()
    issue_id = uuid4()
    actor_id = uuid4()

    entry = create_comment(
        session,
        issue_id=issue_id,
        actor_id=actor_id,
        body="comment body",
    )

    session.add.assert_called_once_with(entry)
    session.commit.assert_called_once()
    session.refresh.assert_called_once_with(entry)
    assert entry.entry_type == "comment"
    assert entry.issue_id == issue_id
    assert entry.actor_id == actor_id
    assert entry.body == "comment body"


def test_update_comment_only_allows_author_and_sets_edited_time():
    actor_id = uuid4()
    entry = SimpleNamespace(
        actor_id=actor_id,
        entry_type="comment",
        deleted_at=None,
        body="before",
        edited_at=None,
    )
    session = MagicMock()
    session.scalar.return_value = entry

    updated = update_comment(
        session,
        comment_id=uuid4(),
        actor_id=actor_id,
        body="after",
    )

    assert updated.body == "after"
    assert updated.edited_at.tzinfo == UTC
    session.commit.assert_called_once()


def test_update_comment_forbids_other_author():
    entry = SimpleNamespace(actor_id=uuid4(), deleted_at=None)
    session = MagicMock()
    session.scalar.return_value = entry

    with pytest.raises(CommentNotOwnedError):
        update_comment(
            session,
            comment_id=uuid4(),
            actor_id=uuid4(),
            body="unauthorized edit",
        )

    session.commit.assert_not_called()


def test_delete_comment_soft_deletes_and_forbids_other_author():
    actor_id = uuid4()
    entry = SimpleNamespace(actor_id=actor_id, deleted_at=None)
    session = MagicMock()
    session.scalar.return_value = entry

    delete_comment(session, comment_id=uuid4(), actor_id=actor_id)

    assert entry.deleted_at is not None
    session.commit.assert_called_once()

    session.scalar.return_value = SimpleNamespace(actor_id=uuid4(), deleted_at=None)
    session.reset_mock()
    with pytest.raises(CommentNotOwnedError):
        delete_comment(session, comment_id=uuid4(), actor_id=uuid4())
    session.commit.assert_not_called()


def test_update_missing_comment_raises_not_found():
    session = MagicMock()
    session.scalar.return_value = None

    with pytest.raises(CommentNotFoundError):
        update_comment(
            session,
            comment_id=uuid4(),
            actor_id=uuid4(),
            body="body",
        )
