from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.repositories import notification_repository
from app.services.issue_access import accessible_issues


def list_user_notifications(
    session: Session,
    user_id: UUID,
    limit: int = 50,
    *,
    authorization: str,
):
    return notification_repository.list_notifications(
        session,
        recipient_id=user_id,
        limit=limit,
        allowed_issue_ids=accessible_issues(
            notification_repository.list_notification_issue_ids(session, user_id),
            authorization,
        ),
    )


def get_unread_count(
    session: Session,
    user_id: UUID,
    *,
    authorization: str,
) -> int:
    return notification_repository.count_unread_notifications(
        session,
        recipient_id=user_id,
        allowed_issue_ids=accessible_issues(
            notification_repository.list_notification_issue_ids(
                session, user_id, unread_only=True
            ),
            authorization,
        ),
    )


def mark_notification_read(
    session: Session,
    notification_id: UUID,
    user_id: UUID,
    *,
    authorization: str,
) -> None:
    notification = notification_repository.get_notification_for_recipient(
        session,
        notification_id=notification_id,
        recipient_id=user_id,
    )

    if notification is None or notification.issue_id not in accessible_issues(
        [notification.issue_id], authorization
    ):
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
