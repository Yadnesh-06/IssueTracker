from typing import Annotated
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.issue import IssueInternalLookup
from app.services.issue_service import get_issue_internal_lookup

router = APIRouter(
    prefix="/internal/issues",
    tags=["Internal Issues"],
)


@router.get("/{issue_id}", response_model=IssueInternalLookup)
def get_internal_issue_endpoint(
    issue_id: UUID,
    _current_user: Annotated[CurrentUser, Depends(get_current_user)],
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

    return issue
