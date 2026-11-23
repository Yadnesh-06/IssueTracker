from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.processed_event import ProcessedEvent


def claim_event(session: Session, event_id: UUID) -> bool:
    """Claim an event once within the caller's transaction."""

    statement = (
        insert(ProcessedEvent)
        .values(event_id=event_id)
        .on_conflict_do_nothing(
            index_elements=["event_id"],
        )
        .returning(ProcessedEvent.event_id)
    )

    claimed_id = session.execute(
        statement
    ).scalar_one_or_none()

    return claimed_id is not None