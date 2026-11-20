from typing import Annotated
from uuid import UUID

from common.auth import CurrentUser, get_current_user
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.notification_schema import (
    NotificationResponse,
    UnreadCountResponse,
)
from app.services.notification_service import (
    get_unread_count,
    list_user_notifications,
    mark_notification_read,
)

router = APIRouter(
    prefix="/api/notifications",
    tags=["Notifications"],
)


@router.get(
    "",
    response_model=list[NotificationResponse],
)
def get_notifications(
    current_user: Annotated[
        CurrentUser,
        Depends(get_current_user),
    ],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    return list_user_notifications(
        db,
        user_id=current_user.id,
        limit=limit,
    )


@router.get(
    "/unread-count",
    response_model=UnreadCountResponse,
)
def get_unread_notifications_count(
    current_user: Annotated[
        CurrentUser,
        Depends(get_current_user),
    ],
    db: Annotated[Session, Depends(get_db)],
):
    return UnreadCountResponse(
        unread_count=get_unread_count(
            db,
            user_id=current_user.id,
        )
    )


@router.patch(
    "/{notification_id}/read",
    status_code=status.HTTP_204_NO_CONTENT,
)
def read_notification(
    notification_id: UUID,
    current_user: Annotated[
        CurrentUser,
        Depends(get_current_user),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    mark_notification_read(
        db,
        notification_id=notification_id,
        user_id=current_user.id,
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
    )
