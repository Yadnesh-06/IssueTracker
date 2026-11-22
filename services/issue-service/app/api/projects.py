from typing import Annotated
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from common.events import build_event
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from psycopg.errors import UniqueViolation
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Issue, OutboxEvent, Project, ProjectMember
from app.schemas import ProjectCreate, ProjectResponse
from app.schemas.project_member import ProjectMemberCreate, ProjectMemberResponse
from app.services.auth_client import AuthServiceUnavailableError, validate_active_user
from app.services.project_access import (
    find_membership,
    project_ids_for,
    require_project_member,
)

router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
)


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    project_data: ProjectCreate,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    project = Project(
        key=project_data.key,
        name=project_data.name,
        created_by=current_user.id,
        issue_counter=0,
    )

    db.add(project)

    try:
        db.flush()
        db.add(
            ProjectMember(project_id=project.id, user_id=current_user.id, role="admin")
        )
        db.commit()
        db.refresh(project)
    except IntegrityError as exc:
        db.rollback()

        if (
            isinstance(exc.orig, UniqueViolation)
            and exc.orig.diag.constraint_name == "uq_projects_key"
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "PROJECT_KEY_TAKEN",
                    "message": "A project with this key already exists.",
                },
            ) from exc

        raise

    return project


@router.get(
    "",
    response_model=list[ProjectResponse],
)
def get_projects(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    projects = db.scalars(
        select(Project)
        .where(Project.id.in_(project_ids_for(current_user.id)))
        .order_by(Project.key)
        .limit(limit)
        .offset(offset)
    ).all()

    return projects


@router.get("/{project_id}/members", response_model=list[ProjectMemberResponse])
def list_project_members(
    project_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    require_project_member(db, project_id, current_user.id)
    return db.scalars(
        select(ProjectMember)
        .where(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.role, ProjectMember.added_at, ProjectMember.id)
    ).all()


@router.post(
    "/{project_id}/members", response_model=ProjectMemberResponse, status_code=201
)
def add_project_member(
    project_id: UUID,
    data: ProjectMemberCreate,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    require_project_member(db, project_id, current_user.id, admin=True)
    duplicate = HTTPException(
        409,
        detail={"code": "MEMBER_EXISTS", "message": "User is already a project member"},
    )
    if find_membership(db, project_id, data.user_id):
        raise duplicate
    try:
        active = validate_active_user(data.user_id)
    except AuthServiceUnavailableError as exc:
        raise HTTPException(
            503,
            detail={
                "code": "AUTH_SERVICE_UNAVAILABLE",
                "message": "Unable to validate user",
            },
        ) from exc
    if not active:
        raise HTTPException(
            422,
            detail={
                "code": "INVALID_MEMBER",
                "message": "User must be an active registered user",
            },
        )
    membership = ProjectMember(
        project_id=project_id, user_id=data.user_id, role="member"
    )
    db.add(membership)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if (
            isinstance(exc.orig, UniqueViolation)
            and exc.orig.diag.constraint_name == "uq_project_members_project_user"
        ):
            raise duplicate from exc
        raise
    return membership


@router.delete("/{project_id}/members/{user_id}", status_code=204)
def remove_project_member(
    request: Request,
    project_id: UUID,
    user_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    require_project_member(db, project_id, current_user.id, admin=True)
    membership = find_membership(db, project_id, user_id, lock=True)
    if membership is None:
        raise HTTPException(
            404,
            detail={"code": "MEMBER_NOT_FOUND", "message": "Project member not found"},
        )
    if membership.role == "admin":
        raise HTTPException(
            409,
            detail={
                "code": "ADMIN_REMOVAL_FORBIDDEN",
                "message": "Project admin cannot be removed",
            },
        )
    assignments = db.execute(
        update(Issue)
        .where(Issue.project_id == project_id, Issue.assignee_id == user_id)
        .values(assignee_id=None)
        .returning(Issue.id, Issue.key)
    ).all()
    for issue_id, issue_key in assignments:
        event = build_event(
            type="issue.updated",
            request_id=getattr(request.state, "request_id", None),
            payload={
                "issue_id": str(issue_id),
                "project_id": str(project_id),
                "key": issue_key,
                "actor_id": str(current_user.id),
                "changes": [{"field": "assignee_id", "from": str(user_id), "to": None}],
            },
        )
        db.add(
            OutboxEvent(
                event_id=event.event_id,
                type=event.type,
                payload=event.model_dump(mode="json"),
            )
        )
    db.delete(membership)
    db.commit()
