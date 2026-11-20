from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.repositories import notification_repository


def list_user_notifications(
    session: Session,
    user_id: UUID,
    limit: int = 50,
):
    return notification_repository.list_notifications(
        session,
        recipient_id=user_id,
        limit=limit,
    )


def get_unread_count(
    session: Session,
    user_id: UUID,
) -> int:
    return notification_repository.count_unread_notifications(
        session,
        recipient_id=user_id,
    )


def mark_notification_read(
    session: Session,
    notification_id: UUID,
    user_id: UUID,
) -> None:
    notification = (
        notification_repository.get_notification_for_recipient(
            session,
            notification_id=notification_id,
            recipient_id=user_id,
        )
    )

    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "NOTIFICATION_NOT_FOUND",
                "message": "Notification not found",
            },
        )

    if notification.read_at is not None:
        return

    try:
        notification.read_at = datetime.now(UTC)
        session.commit()
    except Exception:
        session.rollback()
        raise
