from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.recipient import Recipient
from app.repositories import watcher_repository


def select_notification_recipients(
    session: Session,
    issue_id: UUID,
    actor_id: UUID,
    mentioned_user_ids: set[UUID] | None = None,
    include_watchers: bool = True,
    additional_user_ids: set[UUID] | None = None,
) -> list[UUID]:
    """Return active recipients, excluding the actor and duplicates."""

    recipient_ids = set()

    if include_watchers:
        recipient_ids.update(
            watcher_repository.get_watchers(session, issue_id)
        )

    recipient_ids.update(mentioned_user_ids or set())
    recipient_ids.update(additional_user_ids or set())

    recipient_ids.discard(actor_id)

    if not recipient_ids:
        return []

    statement = select(Recipient.user_id).where(
        Recipient.user_id.in_(recipient_ids),
        Recipient.status == "active",
    )

    return sorted(session.scalars(statement).all())
