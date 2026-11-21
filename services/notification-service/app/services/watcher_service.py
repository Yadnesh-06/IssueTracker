from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories import watcher_repository


def watch_issue(session: Session, issue_id: UUID, user_id: UUID) -> None:
    """Subscribe a user to an issue."""

    try:
        watcher_repository.add_watcher(
            session,
            issue_id,
            user_id,
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


def unwatch_issue(session: Session, issue_id: UUID, user_id: UUID) -> None:
    """Unsubscribe a user from an issue."""

    try:
        watcher_repository.remove_watcher(
            session,
            issue_id,
            user_id,
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


def list_issue_watchers(session: Session, issue_id: UUID) -> list[UUID]:
    """Retrieve all users watching an issue."""

    return watcher_repository.get_watchers(
        session,
        issue_id,
    )


def is_user_watching(session: Session, issue_id: UUID, user_id: UUID) -> bool:
    """Check whether a user watches an issue."""

    return watcher_repository.is_watching(
        session,
        issue_id,
        user_id,
    )
