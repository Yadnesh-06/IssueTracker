from typing import Annotated
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.watcher_schema import WatchersResponse
from app.services.issue_access import require_watcher_access
from app.services.watcher_service import (
    is_user_watching,
    list_issue_watchers,
    unwatch_issue,
    watch_issue,
)

router = APIRouter(
    prefix="/api/issues",
    tags=["Watchers"],
    dependencies=[Depends(require_watcher_access)],
)


@router.get("/{issue_id}/watchers", response_model=WatchersResponse)
def get_issue_watchers(
    issue_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> WatchersResponse:

    return WatchersResponse(
        watcher_ids=list_issue_watchers(db, issue_id),
        watching=is_user_watching(
            db,
            issue_id,
            current_user.id,
        ),
    )


@router.post("/{issue_id}/watchers", status_code=status.HTTP_204_NO_CONTENT)
def watch_current_issue(
    issue_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:

    watch_issue(db, issue_id, current_user.id)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{issue_id}/watchers", status_code=status.HTTP_204_NO_CONTENT)
def unwatch_current_issue(
    issue_id: UUID,
    current_user: Annotated[
        CurrentUser,
        Depends(get_current_user),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    unwatch_issue(db, issue_id, current_user.id)

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
    )
