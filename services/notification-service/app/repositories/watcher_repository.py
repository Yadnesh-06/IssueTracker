from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.watcher import Watcher


def add_watcher(session: Session, issue_id: UUID, user_id: UUID) -> None:
    """Add a watcher without creating duplicates."""

    statement = (
        insert(Watcher)
        .values(
            issue_id=issue_id,
            user_id=user_id,
        )
        .on_conflict_do_nothing(
            index_elements=["issue_id", "user_id"],
        )
    )

    session.execute(statement)


def remove_watcher(session: Session, issue_id: UUID, user_id: UUID) -> None:
    """Remove a watcher if one exists."""

    statement = delete(Watcher).where(
        Watcher.issue_id == issue_id,
        Watcher.user_id == user_id,
    )

    session.execute(statement)


def get_watchers(session: Session, issue_id: UUID) -> list[UUID]:
    """Return the user IDs watching an issue."""

    statement = (
        select(Watcher.user_id)
        .where(Watcher.issue_id == issue_id)
        .order_by(Watcher.user_id)
    )

    return list(session.scalars(statement).all())


def is_watching(session: Session, issue_id: UUID, user_id: UUID) -> bool:
    """Check whether a user is watching an issue."""

    statement = select(Watcher.user_id).where(
        Watcher.issue_id == issue_id,
        Watcher.user_id == user_id,
    )

    return session.scalar(statement) is not None
