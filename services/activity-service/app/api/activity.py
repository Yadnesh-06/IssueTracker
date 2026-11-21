from typing import Annotated, Literal
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response

from app.core.database import SessionLocal
from app.schemas import ActivityResponse, CommentCreate, CommentResponse
from app.services.activity_query_service import get_activity
from app.services.comment_service import (
    create_comment,
    delete_comment,
    edit_comment,
    publish_comment_added_best_effort,
)
from app.services.issue_client import (
    IssueNotFoundError,
    IssueServiceUnavailableError,
    validate_issue,
)

router = APIRouter(tags=["Activity"])


@router.get(
    "/api/issues/{issue_id}/activity",
    response_model=ActivityResponse,
)
def get_issue_activity(
    issue_id: UUID,
    filter: Literal["all", "comments", "history", "worklog"] = Query(
        default="all"
    ),
    order: Literal["asc", "desc"] = Query(default="asc"),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
):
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
    response_model=CommentResponse,
    status_code=201,
)
def add_issue_comment(
    issue_id: UUID,
    payload: CommentCreate,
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

    try:
        validate_issue(issue_id, authorization)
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

    with SessionLocal() as session:
        comment = create_comment(
            session,
            issue_id=issue_id,
            actor_id=current_user.id,
            body=payload.body,
        )

    publish_comment_added_best_effort(comment)

    return comment


@router.patch(
    "/api/issues/{issue_id}/comments/{comment_id}",
    response_model=CommentResponse,
)
def edit_issue_comment(
    issue_id: UUID,
    comment_id: UUID,
    payload: CommentCreate,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    if SessionLocal is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SERVICE_UNAVAILABLE",
                "message": "Database is unavailable",
            },
        )

    with SessionLocal() as session:
        comment = edit_comment(
            session,
            issue_id=issue_id,
            comment_id=comment_id,
            actor_id=current_user.id,
            body=payload.body,
        )

    if comment is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "COMMENT_NOT_FOUND",
                "message": "Comment not found",
            },
        )

    return comment


@router.delete(
    "/api/issues/{issue_id}/comments/{comment_id}",
    status_code=204,
)
def delete_issue_comment(
    issue_id: UUID,
    comment_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    if SessionLocal is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SERVICE_UNAVAILABLE",
                "message": "Database is unavailable",
            },
        )

    with SessionLocal() as session:
        comment = delete_comment(
            session,
            issue_id=issue_id,
            comment_id=comment_id,
            actor_id=current_user.id,
        )

    if comment is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "COMMENT_NOT_FOUND",
                "message": "Comment not found",
            },
        )

    return Response(status_code=204)
