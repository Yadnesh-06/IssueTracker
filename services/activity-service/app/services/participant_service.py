from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TimelineEntry


def list_issue_participants(session: Session, issue_id: UUID) -> list[UUID]:
    rows = session.execute(
        select(TimelineEntry.actor_id, TimelineEntry.data).where(
            TimelineEntry.issue_id == issue_id,
            TimelineEntry.deleted_at.is_(None),
        )
    ).all()

    participants: set[UUID] = set()
    for actor_id, data in rows:
        participants.add(actor_id)
        for mentioned_id in data.get("mentioned_user_ids", []):
            try:
                participants.add(UUID(mentioned_id))
            except (ValueError, TypeError, AttributeError):
                continue

    return sorted(participants, key=str)
