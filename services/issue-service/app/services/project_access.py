from typing import Annotated
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.issue import Issue
from app.models.project_member import ProjectMember


def project_ids_for(user_id: UUID):
    return select(ProjectMember.project_id).where(ProjectMember.user_id == user_id)


def find_membership(
    db: Session, project_id: UUID, user_id: UUID, *, lock: bool = False
) -> ProjectMember | None:
    query = select(ProjectMember).where(
        ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
    )
    return db.scalar(query.with_for_update() if lock else query)


def require_project_member(
    db: Session, project_id: UUID, user_id: UUID, *, admin: bool = False
) -> ProjectMember:
    membership = find_membership(db, project_id, user_id)
    if membership is None:
        raise HTTPException(
            404, detail={"code": "PROJECT_NOT_FOUND", "message": "Project not found"}
        )
    if admin and membership.role != "admin":
        raise HTTPException(
            403,
            detail={
                "code": "PROJECT_ADMIN_REQUIRED",
                "message": "Project admin required",
            },
        )
    return membership


def require_issue_access(
    issue_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UUID:
    project_id = db.scalar(
        select(Issue.project_id).where(
            Issue.id == issue_id, Issue.project_id.in_(project_ids_for(current_user.id))
        )
    )
    if project_id is None:
        raise HTTPException(
            404, detail={"code": "ISSUE_NOT_FOUND", "message": "Issue not found"}
        )
    return project_id
