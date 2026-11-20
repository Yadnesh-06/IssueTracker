from uuid import UUID

from common.events import build_event
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Issue, IssueStatus, OutboxEvent, Project
from app.repositories.issue_repository import (
    add_issue,
    add_outbox_event,
    allocate_issue_number,
    get_issue_by_id,
    get_issue_subtasks,
)
from app.schemas.issue import IssueCreate, IssueDetail, IssueResponse
from app.services.auth_client import validate_assignee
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


def get_issue_details(db: Session, issue_id: UUID) -> IssueDetail | None:
    """Fetch an issue and its parent key and subtasks for the detail view."""
    issue = get_issue_by_id(db, issue_id)

    if issue is None:
        return None

    parent = (
        get_issue_by_id(db, issue.parent_id)
        if issue.parent_id is not None
        else None
    )
    issue_data = IssueResponse.model_validate(issue).model_dump()

    return IssueDetail.model_validate(
        {
            **issue_data,
            "parent_key": parent.key if parent is not None else None,
            "subtasks": get_issue_subtasks(db, issue.id),
        }
    )


def create_issue(
    db: Session,
    data: IssueCreate,
    reporter_id: UUID,
    access_token: str,
    request_id: str | None = None,
) -> Issue:
    """Create an issue and its outbox event atomically."""

    try:
        project = db.get(Project, data.project_id)

        if project is None:
            raise ProjectNotFoundError()

        if data.parent_id is not None:
            parent = db.get(Issue, data.parent_id)

            if parent is None or parent.project_id != data.project_id:
                raise ParentIssueNotFoundError()

            if parent.parent_id is not None or data.type.value != "task":
                raise InvalidParentIssueError()

        if data.assignee_id is not None and not validate_assignee(
            data.assignee_id,
            access_token,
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

        last_rank = (
            existing_issues[-1].rank if existing_issues else None
        )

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

            last_rank = (
                existing_issues[-1].rank if existing_issues else None
            )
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
                "number": issue.number,
                "type": issue.type.value,
                "title": issue.title,
                "description": issue.description,
                "status": issue.status.value,
                "priority": issue.priority.value,
                "reporter_id": str(issue.reporter_id),
                "assignee_id": (
                    str(issue.assignee_id)
                    if issue.assignee_id
                    else None
                ),
                "parent_id": (
                    str(issue.parent_id) if issue.parent_id else None
                ),
                "labels": issue.labels,
                "story_points": (
                    str(issue.story_points)
                    if issue.story_points is not None
                    else None
                ),
                "start_date": (
                    issue.start_date.isoformat()
                    if issue.start_date
                    else None
                ),
                "due_date": (
                    issue.due_date.isoformat()
                    if issue.due_date
                    else None
                ),
                "rank": issue.rank,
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
