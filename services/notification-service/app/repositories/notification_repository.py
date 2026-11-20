from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.notification import Notification


def list_notifications(
    session: Session,
    recipient_id: UUID,
    limit: int = 50,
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

    return list(session.scalars(statement).all())


def count_unread_notifications(
    session: Session,
    recipient_id: UUID,
) -> int:
    statement = (
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.recipient_id == recipient_id,
            Notification.read_at.is_(None),
        )
    )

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
