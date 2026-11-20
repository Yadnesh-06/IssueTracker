
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import Issue, OutboxEvent, Project


def allocate_issue_number(
    db: Session,
    project_id: UUID,
) -> tuple[str, int] | None:
    """Atomically allocate the next issue number for a project."""
    result = db.execute(
        update(Project)
        .where(Project.id == project_id)
        .values(issue_counter=Project.issue_counter + 1)
        .returning(Project.key, Project.issue_counter)
    ).one_or_none()

    if result is None:
        return None

    return result.key, result.issue_counter


def get_issue_by_id(
    db: Session,
    issue_id: UUID,
) -> Issue | None:
    """Fetch an issue by its UUID."""
    return db.get(Issue, issue_id)


def add_issue(
    db: Session,
    issue: Issue,
) -> None:
    """Add an issue to the current transaction."""
    db.add(issue)


def add_outbox_event(
    db: Session,
    event: OutboxEvent,
) -> None:
    """Add an outbox event to the current transaction."""
    db.add(event)
