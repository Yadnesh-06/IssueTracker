from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, aliased

from app.models import (
    Issue,
    IssueLink,
    IssueLinkType,
    IssuePriority,
    IssueStatus,
    IssueType,
    OutboxEvent,
    Project,
    Sprint,
    SprintState,
)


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


def get_issue_subtasks(
    db: Session,
    parent_id: UUID,
) -> list[Issue]:
    """Fetch an issue's subtasks in stable key order."""
    return list(
        db.scalars(
            select(Issue)
            .where(Issue.parent_id == parent_id)
            .order_by(Issue.key, Issue.id)
        ).all()
    )



def get_issue_links(db: Session, issue_id: UUID) -> list[dict]:
    """Fetch linked issues in either direction with the visible relationship."""
    outgoing = db.execute(
        select(
            Issue.id,
            Issue.key,
            Issue.title,
            IssueLink.link_type,
        )
        .join(IssueLink, IssueLink.linked_issue_id == Issue.id)
        .where(IssueLink.issue_id == issue_id)
    ).all()

    incoming = db.execute(
        select(
            Issue.id,
            Issue.key,
            Issue.title,
            IssueLink.link_type,
        )
        .join(IssueLink, IssueLink.issue_id == Issue.id)
        .where(IssueLink.linked_issue_id == issue_id)
    ).all()

    reverse_types = {
        IssueLinkType.BLOCKS: "is_blocked_by",
        IssueLinkType.RELATES_TO: "relates_to",
        IssueLinkType.DUPLICATES: "duplicates",
    }

    links = [
        {
            "linked_issue_id": row.id,
            "linked_issue_key": row.key,
            "linked_issue_title": row.title,
            "link_type": row.link_type.value,
        }
        for row in outgoing
    ]
    links.extend(
        {
            "linked_issue_id": row.id,
            "linked_issue_key": row.key,
            "linked_issue_title": row.title,
            "link_type": reverse_types[row.link_type],
        }
        for row in incoming
    )

    return sorted(links, key=lambda link: link["linked_issue_key"])

def list_issues(
    db: Session,
    *,
    project_id: UUID | None,
    statuses: list[IssueStatus] | None,
    priorities: list[IssuePriority] | None,
    types: list[IssueType] | None,
    assignee_id: UUID | None,
    unassigned_only: bool,
    label: str | None,
    parent_id: UUID | None,
    query: str | None,
    order: str,
    limit: int,
    offset: int,
    sprint_id: UUID | None = None,
    backlog_only: bool = False,
    active_sprint_only: bool = False,
) -> tuple[list[tuple[Issue, str | None]], int]:
    """Return a filtered issue page and its total matching row count."""
    filters = []
    if project_id is not None:
        filters.append(Issue.project_id == project_id)
    if statuses is not None:
        filters.append(Issue.status.in_(statuses))
    if priorities is not None:
        filters.append(Issue.priority.in_(priorities))
    if types is not None:
        filters.append(Issue.type.in_(types))
    if unassigned_only:
        filters.append(Issue.assignee_id.is_(None))
    elif assignee_id is not None:
        filters.append(Issue.assignee_id == assignee_id)
    if label is not None:
        filters.append(Issue.labels.contains([label]))
    if parent_id is not None:
        filters.append(Issue.parent_id == parent_id)
    if backlog_only:
        filters.append(Issue.sprint_id.is_(None))
    elif sprint_id is not None:
        filters.append(Issue.sprint_id == sprint_id)
    elif active_sprint_only and project_id is not None:
        filters.append(
            Issue.sprint_id.in_(
                select(Sprint.id).where(
                    Sprint.project_id == project_id,
                    Sprint.state == SprintState.ACTIVE,
                )
            )
        )
    if query is not None:
        filters.append(
            or_(
                Issue.title.ilike(f"%{query}%"),
                Issue.title.bool_op("%")(query),
            )
        )

    total = db.scalar(select(func.count(Issue.id)).where(*filters)) or 0
    parent = aliased(Issue)
    statement = (
        select(Issue, parent.key)
        .outerjoin(parent, Issue.parent_id == parent.id)
        .where(*filters)
    )

    if query is not None:
        statement = statement.order_by(func.similarity(Issue.title, query).desc())

    if order == "rank":
        statement = statement.order_by(Issue.rank, Issue.id)
    else:
        statement = statement.order_by(Issue.created_at.desc(), Issue.id)

    rows = db.execute(statement.limit(limit).offset(offset)).all()
    return [(row[0], row[1]) for row in rows], total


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
