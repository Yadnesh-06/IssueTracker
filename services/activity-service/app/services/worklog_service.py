from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import TimelineEntry


def create_worklog(
    session: Session,
    *,
    issue_id: UUID,
    actor_id: UUID,
    minutes: int,
    body: str | None,
    started_at: datetime | None,
) -> TimelineEntry:
    actual_started_at = started_at or datetime.now(UTC)
    entry = TimelineEntry(
        issue_id=issue_id,
        entry_type="worklog",
        actor_id=actor_id,
        body=body,
        data={
            "minutes": minutes,
            "started_at": actual_started_at.isoformat(),
        },
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry
