import enum
from datetime import date
from decimal import Decimal
from uuid import UUID

from common.events import build_event
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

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
from app.repositories.issue_repository import (
    add_issue,
    add_outbox_event,
    allocate_issue_number,
    get_issue_by_id,
    get_issue_links,
    get_issue_subtasks,
)
from app.repositories.issue_repository import (
    list_issues as query_issues,
)
from app.schemas.issue import (
    IssueCreate,
    IssueDetail,
    IssueInternalLookup,
    IssueListItem,
    IssueListResponse,
    IssuePatch,
    IssueReplace,
    IssueResponse,
)
from app.services.auth_client import validate_active_user
from app.utils.ranking import (
    RankSpaceExhaustedError,
    rank_between,
    rebalance_ranks,
)


class ProjectNotFoundError(Exception):
    pass


class ParentIssueNotFoundError(Exception):
    pass


class InvalidParentIssueError(Exception):
    pass


class InvalidAssigneeError(Exception):
    pass


class IssueNotFoundError(Exception):
    pass


class InvalidIssueLinkError(Exception):
    pass


class DuplicateIssueLinkError(Exception):
    pass


class InvalidIssueUpdateError(Exception):
    pass


class InvalidRankMoveError(Exception):
    pass


class IssueNotReporterError(Exception):
    pass


class IssueHasSubtasksError(Exception):
    pass


class InvalidSprintAssignmentError(Exception):
    pass


EDITABLE_ISSUE_FIELDS = (
    "type",
    "title",
    "description",
    "status",
    "priority",
    "assignee_id",
    "labels",
    "story_points",
    "start_date",
    "due_date",
    "sprint_id",
)


def _serialize_issue_change(field: str, value):
    if field == "description":
        return None
    if value is None:
        return None
    if field == "labels":
        return sorted(value)
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (date, Decimal)):
        return str(value) if isinstance(value, Decimal) else value.isoformat()
    return value


def get_issue_details(db: Session, issue_id: UUID) -> IssueDetail | None:
    """Fetch an issue and its parent key and subtasks for the detail view."""
    issue = get_issue_by_id(db, issue_id)

    if issue is None:
        return None

    parent = (
        get_issue_by_id(db, issue.parent_id) if issue.parent_id is not None else None
    )
    issue_data = IssueResponse.model_validate(issue).model_dump()

    return IssueDetail.model_validate(
        {
            **issue_data,
            "parent_key": parent.key if parent is not None else None,
            "subtasks": get_issue_subtasks(db, issue.id),
            "issue_links": get_issue_links(db, issue.id),
        }
    )


def get_issue_internal_lookup(
    db: Session,
    issue_id: UUID,
) -> IssueInternalLookup | None:
    """Return the issue metadata used by trusted internal services."""
    issue = get_issue_by_id(db, issue_id)

    if issue is None:
        return None

    return IssueInternalLookup.model_validate(issue)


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
    viewer_id: UUID | None = None,
) -> IssueListResponse:
    rows, total = query_issues(
        db,
        project_id=project_id,
        statuses=statuses,
        priorities=priorities,
        types=types,
        assignee_id=assignee_id,
        unassigned_only=unassigned_only,
        label=label,
        parent_id=parent_id,
        query=query,
        sprint_id=sprint_id,
        backlog_only=backlog_only,
        active_sprint_only=active_sprint_only,
        viewer_id=viewer_id,
        order=order,
        limit=limit,
        offset=offset,
    )

    items = []
    for issue, parent_key in rows:
        issue_data = IssueResponse.model_validate(issue).model_dump()
        items.append(
            IssueListItem.model_validate({**issue_data, "parent_key": parent_key})
        )

    return IssueListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


def rank_issue(
    db: Session,
    issue_id: UUID,
    *,
    before_id: UUID | None,
    after_id: UUID | None,
) -> Issue:
    """Move an issue between adjacent project ranks without emitting history."""
    try:
        issue = get_issue_by_id(db, issue_id)
        if issue is None:
            raise IssueNotFoundError()

        # Serialize rank allocation and rebalancing with issue creation.
        db.scalar(
            select(Project)
            .where(Project.id == issue.project_id)
            .with_for_update()
        )
        project_issues = db.scalars(
            select(Issue)
            .where(Issue.project_id == issue.project_id)
            .order_by(Issue.rank, Issue.id)
            .with_for_update()
        ).all()
        current = next((row for row in project_issues if row.id == issue_id), None)
        if current is None:
            raise IssueNotFoundError()

        if (
            before_id == issue_id
            or after_id == issue_id
            or (before_id is not None and before_id == after_id)
        ):
            raise InvalidRankMoveError("A rank neighbor must be a different issue")

        remaining = [row for row in project_issues if row.id != issue_id]
        indexes = {row.id: index for index, row in enumerate(remaining)}
        if (before_id is not None and before_id not in indexes) or (
            after_id is not None and after_id not in indexes
        ):
            raise InvalidRankMoveError(
                "Rank neighbors must belong to the same project"
            )

        if before_id is not None and after_id is not None:
            if indexes[before_id] != indexes[after_id] + 1:
                raise InvalidRankMoveError("Rank neighbors must be adjacent")
        elif before_id is not None and indexes[before_id] != 0:
            raise InvalidRankMoveError(
                "before_id must be the first issue when after_id is omitted"
            )
        elif after_id is not None and indexes[after_id] != len(remaining) - 1:
            raise InvalidRankMoveError(
                "after_id must be the last issue when before_id is omitted"
            )

        def neighbor_ranks() -> tuple[str | None, str | None]:
            lower_rank = next(
                (row.rank for row in remaining if row.id == after_id), None
            )
            upper_rank = next(
                (row.rank for row in remaining if row.id == before_id), None
            )
            if before_id is None and after_id is None and remaining:
                lower_rank = remaining[-1].rank
            return lower_rank, upper_rank

        lower_rank, upper_rank = neighbor_ranks()
        try:
            new_rank = rank_between(lower_rank, upper_rank)
        except RankSpaceExhaustedError:
            new_ranks = rebalance_ranks(len(remaining))
            for row, rank in zip(remaining, new_ranks, strict=True):
                row.rank = rank
            db.flush()
            lower_rank, upper_rank = neighbor_ranks()
            new_rank = rank_between(lower_rank, upper_rank)

        current.rank = new_rank
        db.commit()
        db.refresh(current)
        return current
    except Exception:
        db.rollback()
        raise


def update_issue(
    db: Session,
    issue_id: UUID,
    data: IssuePatch | IssueReplace,
    actor_id: UUID,
    request_id: str | None = None,
) -> Issue:
    """Update an issue and record its changes atomically."""
    try:
        issue = get_issue_by_id(db, issue_id)
        if issue is None:
            raise IssueNotFoundError()

        updates = data.model_dump(exclude_unset=True)
        new_start_date = updates.get("start_date", issue.start_date)
        new_due_date = updates.get("due_date", issue.due_date)
        if (
            new_start_date is not None
            and new_due_date is not None
            and new_start_date > new_due_date
        ):
            raise InvalidIssueUpdateError("Start date cannot be after due date")

        if "sprint_id" in updates and updates["sprint_id"] is not None:
            sprint = db.scalar(
                select(Sprint)
                .where(Sprint.id == updates["sprint_id"])
                .with_for_update()
            )
            if (
                sprint is None
                or sprint.project_id != issue.project_id
                or sprint.state == SprintState.COMPLETED
            ):
                raise InvalidSprintAssignmentError()

        changes = []
        for field in EDITABLE_ISSUE_FIELDS:
            if field not in updates:
                continue

            old_value = getattr(issue, field)
            new_value = updates[field]
            if old_value == new_value:
                continue

            if (
                field == "assignee_id"
                and new_value is not None
                and not validate_active_user(new_value)
            ):
                raise InvalidAssigneeError()

            changes.append(
                {
                    "field": field,
                    "from": _serialize_issue_change(field, old_value),
                    "to": _serialize_issue_change(field, new_value),
                }
            )
            setattr(issue, field, new_value)

        if changes:
            db.flush()
            event = build_event(
                type="issue.updated",
                request_id=request_id,
                payload={
                    "issue_id": str(issue.id),
                    "project_id": str(issue.project_id),
                    "key": issue.key,
                    "actor_id": str(actor_id),
                    "changes": changes,
                },
            )
            add_outbox_event(
                db,
                OutboxEvent(
                    event_id=event.event_id,
                    type=event.type,
                    payload=event.model_dump(mode="json"),
                ),
            )

        db.commit()
        db.refresh(issue)
        return issue

    except Exception:
        db.rollback()
        raise


def create_issue(
    db: Session,
    data: IssueCreate,
    reporter_id: UUID,
    request_id: str | None = None,
) -> Issue:
    """Create an issue and its outbox event atomically."""

    try:
        project = db.get(Project, data.project_id)

        if project is None:
            raise ProjectNotFoundError()

        parent_key = None
        inherits_parent_sprint = False
        if data.parent_id is not None:
            parent = db.get(Issue, data.parent_id)

            if parent is None or parent.project_id != data.project_id:
                raise ParentIssueNotFoundError()

            if parent.parent_id is not None:
                raise InvalidParentIssueError()

            parent_key = parent.key
            inherits_parent_sprint = True

        sprint_id = data.sprint_id
        if data.parent_id is not None:
            if sprint_id is not None and sprint_id != parent.sprint_id:
                raise InvalidSprintAssignmentError()
            sprint_id = parent.sprint_id
        if sprint_id is not None:
            sprint = db.scalar(
                select(Sprint).where(Sprint.id == sprint_id).with_for_update()
            )
            if (
                sprint is None
                or sprint.project_id != data.project_id
                or (
                    sprint.state == SprintState.COMPLETED
                    and not inherits_parent_sprint
                )
            ):
                raise InvalidSprintAssignmentError()

        if data.assignee_id is not None and not validate_active_user(
            data.assignee_id,
        ):
            raise InvalidAssigneeError()

        allocation = allocate_issue_number(db, data.project_id)

        if allocation is None:
            raise ProjectNotFoundError()

        project_key, issue_number = allocation

        existing_issues = db.scalars(
            select(Issue)
            .where(Issue.project_id == data.project_id)
            .order_by(Issue.rank, Issue.id)
        ).all()

        last_rank = existing_issues[-1].rank if existing_issues else None

        try:
            new_rank = rank_between(last_rank, None)

        except RankSpaceExhaustedError:
            new_ranks = rebalance_ranks(len(existing_issues))

            for existing_issue, new_existing_rank in zip(
                existing_issues,
                new_ranks,
                strict=True,
            ):
                existing_issue.rank = new_existing_rank

            db.flush()

            last_rank = existing_issues[-1].rank if existing_issues else None
            new_rank = rank_between(last_rank, None)

        issue = Issue(
            project_id=data.project_id,
            number=issue_number,
            key=f"{project_key}-{issue_number}",
            type=data.type,
            title=data.title,
            description=data.description,
            status=IssueStatus.TODO,
            priority=data.priority,
            reporter_id=reporter_id,
            assignee_id=data.assignee_id,
            parent_id=data.parent_id,
            sprint_id=sprint_id,
            labels=data.labels,
            story_points=data.story_points,
            start_date=data.start_date,
            due_date=data.due_date,
            rank=new_rank,
        )

        add_issue(db, issue)
        db.flush()

        event = build_event(
            type="issue.created",
            request_id=request_id,
            payload={
                "issue_id": str(issue.id),
                "project_id": str(issue.project_id),
                "key": issue.key,
                "type": issue.type.value,
                "title": issue.title,
                "status": issue.status.value,
                "priority": issue.priority.value,
                "reporter_id": str(issue.reporter_id),
                "actor_id": str(reporter_id),
                "assignee_id": (str(issue.assignee_id) if issue.assignee_id else None),
                "parent_id": (str(issue.parent_id) if issue.parent_id else None),
                "sprint_id": str(issue.sprint_id) if issue.sprint_id else None,
                "parent_key": parent_key,
            },
        )

        add_outbox_event(
            db,
            OutboxEvent(
                event_id=event.event_id,
                type=event.type,
                payload=event.model_dump(mode="json"),
            ),
        )

        db.commit()
        db.refresh(issue)

        return issue

    except Exception:
        db.rollback()
        raise


def delete_issue(
    db: Session,
    issue_id: UUID,
    actor_id: UUID,
    request_id: str | None = None,
) -> None:
    """Delete a reporter-owned issue and record the event atomically."""
    try:
        issue = get_issue_by_id(db, issue_id)
        if issue is None:
            raise IssueNotFoundError()

        if issue.reporter_id != actor_id:
            raise IssueNotReporterError()

        if get_issue_subtasks(db, issue.id):
            raise IssueHasSubtasksError()

        event = build_event(
            type="issue.deleted",
            request_id=request_id,
            payload={
                "issue_id": str(issue.id),
                "project_id": str(issue.project_id),
                "key": issue.key,
                "actor_id": str(actor_id),
            },
        )
        add_outbox_event(
            db,
            OutboxEvent(
                event_id=event.event_id,
                type=event.type,
                payload=event.model_dump(mode="json"),
            ),
        )
        db.delete(issue)
        db.commit()

    except Exception:
        db.rollback()
        raise


def create_issue_link(
    db: Session,
    issue_id: UUID,
    linked_issue_id: UUID,
    link_type: IssueLinkType,
) -> None:
    """Create a relationship between two issues in the same project."""
    try:
        issue = get_issue_by_id(db, issue_id)
        linked_issue = get_issue_by_id(db, linked_issue_id)

        if issue is None or linked_issue is None:
            raise IssueNotFoundError()

        if issue.id == linked_issue.id or issue.project_id != linked_issue.project_id:
            raise InvalidIssueLinkError()

        issue_id, linked_issue_id = sorted((issue_id, linked_issue_id))

        existing = db.scalar(
            select(IssueLink).where(
                or_(
                    (
                        (IssueLink.issue_id == issue_id)
                        & (IssueLink.linked_issue_id == linked_issue_id)
                    ),
                    (
                        (IssueLink.issue_id == linked_issue_id)
                        & (IssueLink.linked_issue_id == issue_id)
                    ),
                )
            )
        )
        if existing is not None:
            raise DuplicateIssueLinkError()

        db.add(
            IssueLink(
                issue_id=issue_id,
                linked_issue_id=linked_issue_id,
                link_type=link_type,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise


def delete_issue_link(
    db: Session,
    issue_id: UUID,
    linked_issue_id: UUID,
) -> None:
    """Remove a relationship between two issues in either direction."""
    try:
        link = db.scalar(
            select(IssueLink).where(
                or_(
                    (
                        (IssueLink.issue_id == issue_id)
                        & (IssueLink.linked_issue_id == linked_issue_id)
                    ),
                    (
                        (IssueLink.issue_id == linked_issue_id)
                        & (IssueLink.linked_issue_id == issue_id)
                    ),
                )
            )
        )
        if link is None:
            raise IssueNotFoundError()

        db.delete(link)
        db.commit()
    except Exception:
        db.rollback()
        raise
