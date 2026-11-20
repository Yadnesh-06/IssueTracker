from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.recipient import Recipient
from app.repositories import watcher_repository


def select_notification_recipients(
        session: Session,
        issue_id: UUID,
        actor_id: UUID,
        mentioned_user_id: set[UUID] | None = None
) -> list[UUID]:
    """Select eligible recipients for an issue activity notification."""

    # Retrive existing watchers
    watcher_ids = set(watcher_repository.get_watchers(session, issue_id))

    # Icnlude users explicitly mentioned in the activity.
    recipient_ids = watcher_ids | (mentioned_user_id or set())

    # Never notify the user who performed the action.
    recipient_ids.discard(actor_id)

    if not recipient_ids:
        return []

    # Only active users in the recipient directory are eligible for notifications.
    statement = select(Recipient.user_id).where(
        Recipient.user_id.in_(recipient_ids),
        Recipient.status == "active",
    )

    eligible_ids = session.scalars(statement).all()

    return sorted(eligible_ids)