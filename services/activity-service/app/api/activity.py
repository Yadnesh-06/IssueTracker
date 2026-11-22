from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.core.database import SessionLocal
from app.schemas import ActivityResponse
from app.services.activity_query_service import get_activity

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
