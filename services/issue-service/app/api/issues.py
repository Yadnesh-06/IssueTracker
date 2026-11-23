from typing import Annotated, Literal
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from common.exceptions import AppError
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import IssuePriority, IssueStatus, IssueType
from app.schemas.issue import (
    IssueCreate,
    IssueDetail,
    IssueLinkCreate,
    IssueListResponse,
    IssuePatch,
    IssueRankResponse,
    IssueRankUpdate,
    IssueReplace,
    IssueResponse,
)
from app.services.auth_client import AuthServiceUnavailableError
from app.services.issue_service import (
    DuplicateIssueLinkError,
    InvalidAssigneeError,
    InvalidIssueLinkError,
    InvalidIssueUpdateError,
    InvalidParentIssueError,
    InvalidRankMoveError,
    InvalidSprintAssignmentError,
    IssueHasSubtasksError,
    IssueNotFoundError,
    IssueNotReporterError,
    ParentIssueNotFoundError,
    ProjectNotFoundError,
    create_issue,
    create_issue_link,
    delete_issue,
    delete_issue_link,
    get_issue_details,
    list_issues,
    rank_issue,
    update_issue,
)
from app.services.project_access import (
    find_membership,
    require_issue_access,
    require_project_member,
)

router = APIRouter(prefix="/issues", tags=["Issues"])


@router.patch(
    "/{issue_id}/rank",
    response_model=IssueRankResponse,
    dependencies=[Depends(require_issue_access)],
)
def rank_issue_endpoint(
    issue_id: UUID,
    data: IssueRankUpdate,
    _current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> IssueRankResponse:
    try:
        issue = rank_issue(
            db,
            issue_id,
            before_id=data.before_id,
            after_id=data.after_id,
        )
    except IssueNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ISSUE_NOT_FOUND", "message": "Issue not found"},
        ) from exc
    except InvalidRankMoveError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_RANK_MOVE", "message": str(exc)},
        ) from exc

    return IssueRankResponse(id=issue.id, rank=issue.rank)


@router.get("", response_model=IssueListResponse)
def list_issues_endpoint(
    _current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    project: UUID | None = None,
    statuses: Annotated[list[IssueStatus] | None, Query(alias="status")] = None,
    priorities: Annotated[
        list[IssuePriority] | None,
        Query(alias="priority"),
    ] = None,
    types: Annotated[list[IssueType] | None, Query(alias="type")] = None,
    assignee: str | None = None,
    label: str | None = Query(default=None, min_length=1),
    parent: UUID | None = None,
    q: str | None = Query(default=None, min_length=1),
    order: Literal["rank", "-created_at"] = "-created_at",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    sprint: str | None = None,
) -> IssueListResponse:
    if project is not None:
        require_project_member(db, project, _current_user.id)
    sprint_id = None
    backlog_only = sprint == "none"
    active_sprint_only = sprint == "active"
    if sprint is not None and sprint not in {"none", "active"}:
        try:
            sprint_id = UUID(sprint)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "code": "INVALID_SPRINT_FILTER",
                    "message": "Sprint must be 'none', 'active', or a UUID",
                },
            ) from exc
    if active_sprint_only and project is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "PROJECT_REQUIRED",
                "message": "Project is required with sprint=active",
            },
        )

    assignee_id = None
    unassigned_only = False
    if assignee == "none":
        unassigned_only = True
    elif assignee is not None:
        try:
            assignee_id = UUID(assignee)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "code": "INVALID_ASSIGNEE_FILTER",
                    "message": "Assignee must be a UUID or 'none'",
                },
            ) from exc

    return list_issues(
        db,
        project_id=project,
        viewer_id=_current_user.id,
        statuses=statuses,
        priorities=priorities,
        types=types,
        assignee_id=assignee_id,
        unassigned_only=unassigned_only,
        label=label,
        parent_id=parent,
        query=q.strip() if q is not None else None,
        sprint_id=sprint_id,
        backlog_only=backlog_only,
        active_sprint_only=active_sprint_only,
        order=order,
        limit=limit,
        offset=offset,
    )


def _validate_assignee_membership(
    db: Session, project_id: UUID, assignee_id: UUID | None
):
    if (
        assignee_id is not None
        and find_membership(db, project_id, assignee_id, lock=True) is None
    ):
        raise InvalidAssigneeError()


def _update_issue_response(
    issue_id: UUID,
    data: IssuePatch | IssueReplace,
    request: Request,
    current_user: CurrentUser,
    db: Session,
    project_id: UUID,
) -> IssueDetail:
    if {"project_id", "parent_id"}.intersection(data.model_fields_set):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "IMMUTABLE_FIELD",
                "message": "Project and parent cannot be changed",
            },
        )

    try:
        _validate_assignee_membership(db, project_id, data.assignee_id)
        issue = update_issue(
            db=db,
            issue_id=issue_id,
            data=data,
            actor_id=current_user.id,
            request_id=getattr(request.state, "request_id", None),
        )
    except IssueNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ISSUE_NOT_FOUND", "message": "Issue not found"},
        ) from exc
    except InvalidAssigneeError as exc:
        raise AppError(
            code="INVALID_ASSIGNEE",
            message="Assignee must be an active project member.",
            status=status.HTTP_422_UNPROCESSABLE_CONTENT,
            details={"field": "assignee_id"},
        ) from exc
    except InvalidSprintAssignmentError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_SPRINT",
                "message": "Sprint must belong to the issue project and not be completed",
            },
        ) from exc
    except InvalidParentIssueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_PARENT_ISSUE",
                "message": "Only a top-level issue can have subtasks",
            },
        ) from exc
    except InvalidIssueUpdateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_ISSUE_UPDATE",
                "message": str(exc),
            },
        ) from exc
    except AuthServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "DEPENDENCY_UNAVAILABLE",
                "message": "Unable to validate assignee",
            },
        ) from exc

    details = get_issue_details(db, issue.id)
    if details is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ISSUE_NOT_FOUND", "message": "Issue not found"},
        )
    return details


@router.put("/{issue_id}", response_model=IssueDetail)
def replace_issue_endpoint(
    issue_id: UUID,
    data: IssueReplace,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    project_id: Annotated[UUID, Depends(require_issue_access)],
    db: Annotated[Session, Depends(get_db)],
) -> IssueDetail:
    return _update_issue_response(
        issue_id,
        data,
        request,
        current_user,
        db,
        project_id,
    )


@router.patch("/{issue_id}", response_model=IssueDetail)
def patch_issue_endpoint(
    issue_id: UUID,
    data: IssuePatch,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    project_id: Annotated[UUID, Depends(require_issue_access)],
    db: Annotated[Session, Depends(get_db)],
) -> IssueDetail:
    return _update_issue_response(
        issue_id,
        data,
        request,
        current_user,
        db,
        project_id,
    )


@router.get(
    "/{issue_id}",
    response_model=IssueDetail,
    dependencies=[Depends(require_issue_access)],
)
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


@router.delete(
    "/{issue_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=[Depends(require_issue_access)],
)
def delete_issue_endpoint(
    issue_id: UUID,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    try:
        delete_issue(
            db=db,
            issue_id=issue_id,
            actor_id=current_user.id,
            request_id=getattr(request.state, "request_id", None),
        )
    except IssueNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ISSUE_NOT_FOUND", "message": "Issue not found"},
        ) from exc
    except IssueNotReporterError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "NOT_REPORTER",
                "message": "Only the reporter can delete this issue",
            },
        ) from exc
    except IssueHasSubtasksError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "HAS_SUBTASKS",
                "message": "Issues with subtasks cannot be deleted",
            },
        ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "",
    response_model=IssueResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_issue_endpoint(
    data: IssueCreate,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> IssueResponse:
    require_project_member(db, data.project_id, current_user.id)
    try:
        _validate_assignee_membership(db, data.project_id, data.assignee_id)
        issue = create_issue(
            db=db,
            data=data,
            reporter_id=current_user.id,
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
                "message": "Only a top-level issue can have subtasks",
            },
        ) from exc

    except InvalidAssigneeError as exc:
        raise AppError(
            code="INVALID_ASSIGNEE",
            message="Assignee must be an active project member.",
            status=status.HTTP_422_UNPROCESSABLE_CONTENT,
            details={"field": "assignee_id"},
        ) from exc

    except InvalidSprintAssignmentError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_SPRINT",
                "message": "Sprint must belong to the issue project and not be completed",
            },
        ) from exc

    except AuthServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "DEPENDENCY_UNAVAILABLE",
                "message": "Unable to validate assignee",
            },
        ) from exc


@router.post(
    "/{issue_id}/links",
    response_model=IssueDetail,
    dependencies=[Depends(require_issue_access)],
)
def create_issue_link_endpoint(
    issue_id: UUID,
    data: IssueLinkCreate,
    _current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> IssueDetail:
    require_issue_access(data.linked_issue_id, _current_user, db)
    try:
        create_issue_link(
            db,
            issue_id,
            data.linked_issue_id,
            data.link_type,
        )
    except IssueNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ISSUE_NOT_FOUND", "message": "Issue not found"},
        ) from exc
    except InvalidIssueLinkError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_ISSUE_LINK",
                "message": "Issues must be different and belong to the same project",
            },
        ) from exc
    except DuplicateIssueLinkError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_ISSUE_LINK",
                "message": "These issues are already linked",
            },
        ) from exc

    details = get_issue_details(db, issue_id)
    if details is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ISSUE_NOT_FOUND", "message": "Issue not found"},
        )
    return details


@router.delete(
    "/{issue_id}/links/{linked_issue_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=[Depends(require_issue_access)],
)
def delete_issue_link_endpoint(
    issue_id: UUID,
    linked_issue_id: UUID,
    _current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    try:
        delete_issue_link(db, issue_id, linked_issue_id)
    except IssueNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ISSUE_LINK_NOT_FOUND", "message": "Issue link not found"},
        ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)
