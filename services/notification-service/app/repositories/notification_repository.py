from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.notification import Notification


def list_notifications(
    session: Session,
    recipient_id: UUID,
    limit: int = 50,
    allowed_issue_ids: set[UUID] | None = None,
) -> list[Notification]:
    statement = (
        select(Notification)
        .where(Notification.recipient_id == recipient_id)
        .order_by(
            Notification.created_at.desc(),
            Notification.id.desc(),
        )
        .limit(limit)
    )

    if allowed_issue_ids is not None:
        statement = statement.where(Notification.issue_id.in_(allowed_issue_ids))
    return list(session.scalars(statement).all())


def count_unread_notifications(
    session: Session,
    recipient_id: UUID,
    allowed_issue_ids: set[UUID] | None = None,
) -> int:
    statement = (
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.recipient_id == recipient_id,
            Notification.read_at.is_(None),
        )
    )

    if allowed_issue_ids is not None:
        statement = statement.where(Notification.issue_id.in_(allowed_issue_ids))
    return session.scalar(statement) or 0


def get_notification_for_recipient(
    session: Session,
    notification_id: UUID,
    recipient_id: UUID,
) -> Notification | None:
    statement = select(Notification).where(
        Notification.id == notification_id,
        Notification.recipient_id == recipient_id,
    )

    return session.scalar(statement)


def list_notification_issue_ids(
    session: Session,
    recipient_id: UUID,
    *,
    unread_only: bool = False,
) -> list[UUID]:
    statement = select(Notification.issue_id).where(
        Notification.recipient_id == recipient_id
    )
    if unread_only:
        statement = statement.where(Notification.read_at.is_(None))
    return list(session.scalars(statement.distinct()).all())
