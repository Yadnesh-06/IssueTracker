from typing import Annotated, Literal
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status

from app.core.database import SessionLocal
from app.schemas import (
    ActivityEntryResponse,
    ActivityResponse,
    CommentWrite,
    ParticipantsResponse,
    WorklogWrite,
)
from app.services.activity_query_service import get_activity
from app.services.comment_service import (
    CommentNotFoundError,
    CommentNotOwnedError,
    create_comment,
    delete_comment,
    get_comment,
    publish_comment_added_best_effort,
    update_comment,
)
from app.services.issue_client import (
    IssueContext,
    IssueNotFoundError,
    IssueServiceUnavailableError,
    get_issue_context,
)
from app.services.participant_service import list_issue_participants
from app.services.worklog_service import create_worklog

router = APIRouter(tags=["Activity"])


def require_issue_context(issue_id: UUID, authorization: str) -> IssueContext:
    try:
        return get_issue_context(issue_id, authorization)
    except IssueNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "ISSUE_NOT_FOUND",
                "message": "Issue not found",
            },
        ) from exc
    except IssueServiceUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "ISSUE_SERVICE_UNAVAILABLE",
                "message": "Unable to validate issue",
            },
        ) from exc


def require_issue_access(issue_id: UUID, authorization: str) -> str:
    return require_issue_context(issue_id, authorization).key


@router.get(
    "/api/issues/{issue_id}/activity",
    response_model=ActivityResponse,
)
def get_issue_activity(
    issue_id: UUID,
    _current_user: Annotated[CurrentUser, Depends(get_current_user)],
    authorization: Annotated[str, Header()],
    filter: Literal["all", "comments", "history", "worklog"] = Query(default="all"),
    order: Literal["asc", "desc"] = Query(default="asc"),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
):
    require_issue_access(issue_id, authorization)
    if SessionLocal is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SERVICE_UNAVAILABLE",
                "message": "Database is unavailable",
            },
        )

    try:
        with SessionLocal() as session:
            items, next_cursor, worklog_total_minutes = get_activity(
                session,
                issue_id,
                filter_by=filter,
                order=order,
                limit=limit,
                cursor=cursor,
            )

        response = {
            "items": items,
            "next_cursor": next_cursor,
        }

        if filter == "worklog":
            response["worklog_total_minutes"] = worklog_total_minutes

        return response

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_CURSOR",
                "message": "The activity cursor is invalid",
            },
        ) from exc


@router.post(
    "/api/issues/{issue_id}/comments",
    response_model=ActivityEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_issue_comment(
    issue_id: UUID,
    payload: CommentWrite,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    authorization: Annotated[str, Header()],
):
    if SessionLocal is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SERVICE_UNAVAILABLE",
                "message": "Database is unavailable",
            },
        )

    issue_context = require_issue_context(issue_id, authorization)

    with SessionLocal() as session:
        comment = create_comment(
            session,
            issue_id=issue_id,
            actor_id=current_user.id,
            body=payload.body,
        )

    publish_comment_added_best_effort(
        comment,
        issue_context.key,
        issue_context.project_member_ids,
    )

    return comment


@router.patch(
    "/api/comments/{comment_id}",
    response_model=ActivityEntryResponse,
)
def edit_issue_comment(
    comment_id: UUID,
    data: CommentWrite,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    authorization: Annotated[str, Header()],
):
    if SessionLocal is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")

    try:
        with SessionLocal() as session:
            comment = get_comment(session, comment_id)
            require_issue_access(comment.issue_id, authorization)
            return update_comment(
                session,
                comment_id=comment_id,
                actor_id=current_user.id,
                body=data.body,
            )
    except CommentNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "COMMENT_NOT_FOUND", "message": "Comment not found"},
        ) from exc
    except CommentNotOwnedError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "COMMENT_FORBIDDEN",
                "message": "Only the comment author can edit it",
            },
        ) from exc


@router.delete(
    "/api/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_issue_comment(
    comment_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    authorization: Annotated[str, Header()],
) -> Response:
    if SessionLocal is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")

    try:
        with SessionLocal() as session:
            comment = get_comment(session, comment_id)
            require_issue_access(comment.issue_id, authorization)
            delete_comment(
                session,
                comment_id=comment_id,
                actor_id=current_user.id,
            )
    except CommentNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "COMMENT_NOT_FOUND", "message": "Comment not found"},
        ) from exc
    except CommentNotOwnedError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "COMMENT_FORBIDDEN",
                "message": "Only the comment author can delete it",
            },
        ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/issues/{issue_id}/worklogs",
    response_model=ActivityEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_issue_worklog(
    issue_id: UUID,
    data: WorklogWrite,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    authorization: Annotated[str, Header()],
):
    require_issue_access(issue_id, authorization)
    if SessionLocal is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")

    with SessionLocal() as session:
        return create_worklog(
            session,
            issue_id=issue_id,
            actor_id=current_user.id,
            minutes=data.minutes,
            body=data.body,
            started_at=data.started_at,
        )


@router.get(
    "/api/issues/{issue_id}/participants",
    response_model=ParticipantsResponse,
)
def get_issue_participants(
    issue_id: UUID,
    _current_user: Annotated[CurrentUser, Depends(get_current_user)],
    authorization: Annotated[str, Header()],
):
    require_issue_access(issue_id, authorization)
    if SessionLocal is None:
        raise HTTPException(status_code=503, detail="Database is unavailable")

    with SessionLocal() as session:
        participants = list_issue_participants(session, issue_id)
    return ParticipantsResponse(participants=participants)
