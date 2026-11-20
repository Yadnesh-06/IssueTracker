
from typing import Annotated
from uuid import UUID

from common.auth import CurrentUser, bearer_scheme, get_current_user
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.issue import IssueCreate, IssueDetail, IssueResponse
from app.services.auth_client import AuthServiceUnavailableError
from app.services.issue_service import (
    InvalidAssigneeError,
    InvalidParentIssueError,
    ParentIssueNotFoundError,
    ProjectNotFoundError,
    create_issue,
    get_issue_details,
)

router = APIRouter(prefix="/issues", tags=["Issues"])


@router.get("/{issue_id}", response_model=IssueDetail)
def get_issue_endpoint(
    issue_id: UUID,
    _current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> IssueDetail:
    issue = get_issue_details(db, issue_id)

    if issue is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "ISSUE_NOT_FOUND",
                "message": "Issue not found",
            },
        )

    return issue


@router.post(
    "",
    response_model=IssueResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_issue_endpoint(
    data: IssueCreate,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    credentials: Annotated[
        HTTPAuthorizationCredentials,
        Depends(bearer_scheme),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> IssueResponse:
    try:
        issue = create_issue(
            db=db,
            data=data,
            reporter_id=current_user.id,
            access_token=credentials.credentials,
            request_id=getattr(request.state, "request_id", None),
        )
        return issue

    except ProjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PROJECT_NOT_FOUND",
                "message": "Project not found",
            },
        ) from exc

    except ParentIssueNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PARENT_ISSUE_NOT_FOUND",
                "message": "Parent issue not found in this project",
            },
        ) from exc

    except InvalidParentIssueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_PARENT_ISSUE",
                "message": "Only a top-level issue can be a parent of a Task",
            },
        ) from exc

    except InvalidAssigneeError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_ASSIGNEE",
                "message": "Assignee does not exist or is not active",
            },
        ) from exc

    except AuthServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "AUTH_SERVICE_UNAVAILABLE",
                "message": "Unable to validate assignee",
            },
        ) from exc
