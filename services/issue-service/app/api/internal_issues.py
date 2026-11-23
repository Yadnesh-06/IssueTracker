from typing import Annotated
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Issue, ProjectMember
from app.schemas.issue import IssueInternalLookup
from app.services.issue_service import get_issue_internal_lookup
from app.services.project_access import project_ids_for, require_issue_access

router = APIRouter(
    prefix="/internal/issues",
    tags=["Internal Issues"],
)


@router.get(
    "/{issue_id}",
    response_model=IssueInternalLookup,
    dependencies=[Depends(require_issue_access)],
)
def get_internal_issue_endpoint(
    issue_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> IssueInternalLookup:
    issue = get_issue_internal_lookup(db, issue_id)

    if issue is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "ISSUE_NOT_FOUND",
                "message": "Issue not found",
            },
        )

    member_ids = db.scalars(
        select(ProjectMember.user_id).where(ProjectMember.project_id == issue.project_id)
    ).all()
    return issue.model_copy(update={"project_member_ids": member_ids})


@router.post("/accessible", response_model=list[UUID])
def get_accessible_issue_ids(
    issue_ids: Annotated[list[UUID], Body(max_length=100)],
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return db.scalars(
        select(Issue.id).where(
            Issue.id.in_(issue_ids),
            Issue.project_id.in_(project_ids_for(current_user.id)),
        )
    ).all()
