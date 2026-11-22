from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TimelineEntry


class CommentNotFoundError(Exception):
    pass


class CommentNotOwnedError(Exception):
    pass


def create_comment(
    session: Session,
    *,
    issue_id: UUID,
    actor_id: UUID,
    body: str,
) -> TimelineEntry:
    entry = TimelineEntry(
        issue_id=issue_id,
        entry_type="comment",
        actor_id=actor_id,
        body=body,
        data={},
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


def _get_comment(session: Session, comment_id: UUID) -> TimelineEntry:
    entry = session.scalar(
        select(TimelineEntry).where(
            TimelineEntry.id == comment_id,
            TimelineEntry.entry_type == "comment",
            TimelineEntry.deleted_at.is_(None),
        )
    )
    if entry is None:
        raise CommentNotFoundError
    return entry


def _require_owner(entry: TimelineEntry, actor_id: UUID) -> None:
    if entry.actor_id != actor_id:
        raise CommentNotOwnedError


def update_comment(
    session: Session,
    *,
    comment_id: UUID,
    actor_id: UUID,
    body: str,
) -> TimelineEntry:
    entry = _get_comment(session, comment_id)
    _require_owner(entry, actor_id)
    entry.body = body
    entry.edited_at = datetime.now(UTC)
    session.commit()
    session.refresh(entry)
    return entry


def delete_comment(
    session: Session,
    *,
    comment_id: UUID,
    actor_id: UUID,
) -> None:
    entry = _get_comment(session, comment_id)
    _require_owner(entry, actor_id)
    entry.deleted_at = datetime.now(UTC)
    session.commit()
