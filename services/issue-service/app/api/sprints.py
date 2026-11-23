from typing import Annotated
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from common.events import build_event
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Issue, IssueStatus, OutboxEvent, Sprint, SprintState
from app.schemas.sprint import (
    SprintCompleteResponse,
    SprintCreate,
    SprintListResponse,
    SprintPatch,
    SprintResponse,
)
from app.services.project_access import (
    find_membership,
    project_ids_for,
    require_project_member,
)

router = APIRouter(prefix="/sprints", tags=["Sprints"])


def _http_error(code: str, message: str, http_status: int):
    return HTTPException(
        status_code=http_status, detail={"code": code, "message": message}
    )


@router.post("", response_model=SprintResponse, status_code=status.HTTP_201_CREATED)
def create_sprint(
    data: SprintCreate,
    _user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    require_project_member(db, data.project_id, _user.id)
    sprint = Sprint(**data.model_dump())
    db.add(sprint)
    db.commit()
    db.refresh(sprint)
    return sprint


@router.get("", response_model=SprintListResponse)
def list_sprints(
    _user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    project: UUID | None = None,
    state: SprintState | None = None,
):
    query = select(Sprint).where(Sprint.project_id.in_(project_ids_for(_user.id)))
    if project is not None:
        require_project_member(db, project, _user.id)
        query = query.where(Sprint.project_id == project)
    if state is not None:
        query = query.where(Sprint.state == state)
    query = query.order_by(Sprint.created_at.desc(), Sprint.id)
    return {"items": db.scalars(query).all()}


@router.patch("/{sprint_id}", response_model=SprintResponse)
def patch_sprint(
    sprint_id: UUID,
    data: SprintPatch,
    _user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    sprint = db.get(Sprint, sprint_id)
    if sprint is None or find_membership(db, sprint.project_id, _user.id) is None:
        raise _http_error(
            "SPRINT_NOT_FOUND", "Sprint not found", status.HTTP_404_NOT_FOUND
        )
    if sprint.state == SprintState.COMPLETED:
        raise _http_error(
            "INVALID_SPRINT_STATE",
            "Completed sprints cannot be edited",
            status.HTTP_409_CONFLICT,
        )
    values = data.model_dump(exclude_unset=True)
    start = values.get("start_date", sprint.start_date)
    end = values.get("end_date", sprint.end_date)
    if start is not None and end is not None and start > end:
        raise _http_error(
            "INVALID_SPRINT_DATES",
            "Start date cannot be after end date",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    for field, value in values.items():
        setattr(sprint, field, value)
    db.commit()
    db.refresh(sprint)
    return sprint


@router.post("/{sprint_id}/start", response_model=SprintResponse)
def start_sprint(
    sprint_id: UUID,
    _user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    sprint = db.get(Sprint, sprint_id)
    if sprint is None or find_membership(db, sprint.project_id, _user.id) is None:
        raise _http_error(
            "SPRINT_NOT_FOUND", "Sprint not found", status.HTTP_404_NOT_FOUND
        )
    if sprint.state != SprintState.PLANNED:
        raise _http_error(
            "INVALID_SPRINT_STATE",
            "Only planned sprints can be started",
            status.HTTP_409_CONFLICT,
        )
    sprint.state = SprintState.ACTIVE
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _http_error(
            "ACTIVE_SPRINT_EXISTS",
            "Project already has an active sprint",
            status.HTTP_409_CONFLICT,
        ) from exc
    db.refresh(sprint)
    return sprint


@router.post("/{sprint_id}/complete", response_model=SprintCompleteResponse)
def complete_sprint(
    sprint_id: UUID,
    request: Request,
    _user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    sprint = db.scalar(select(Sprint).where(Sprint.id == sprint_id).with_for_update())
    if sprint is None or find_membership(db, sprint.project_id, _user.id) is None:
        raise _http_error(
            "SPRINT_NOT_FOUND", "Sprint not found", status.HTTP_404_NOT_FOUND
        )
    if sprint.state != SprintState.ACTIVE:
        raise _http_error(
            "INVALID_SPRINT_STATE",
            "Only active sprints can be completed",
            status.HTTP_409_CONFLICT,
        )

    issues = db.scalars(
        select(Issue)
        .where(Issue.sprint_id == sprint.id, Issue.status != IssueStatus.DONE)
        .order_by(Issue.id)
        .with_for_update()
    ).all()
    sprint.state = SprintState.COMPLETED
    for issue in issues:
        issue.sprint_id = None
        event = build_event(
            type="issue.updated",
            request_id=getattr(request.state, "request_id", None),
            payload={
                "issue_id": str(issue.id),
                "project_id": str(issue.project_id),
                "key": issue.key,
                "actor_id": str(_user.id),
                "changes": [{"field": "sprint_id", "from": str(sprint.id), "to": None}],
            },
        )
        db.add(
            OutboxEvent(
                event_id=event.event_id,
                type=event.type,
                payload=event.model_dump(mode="json"),
            )
        )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(sprint)
    return {"sprint": sprint, "moved_issue_ids": [issue.id for issue in issues]}
