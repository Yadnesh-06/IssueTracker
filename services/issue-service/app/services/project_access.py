from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.project_member import ProjectMember


def project_ids_for(user_id: UUID):
    return select(ProjectMember.project_id).where(ProjectMember.user_id == user_id)


def find_membership(
    db: Session, project_id: UUID, user_id: UUID
) -> ProjectMember | None:
    return db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
        )
    )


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
