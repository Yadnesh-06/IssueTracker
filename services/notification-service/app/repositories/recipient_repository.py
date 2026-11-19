from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.recipient import Recipient


def get_recipient(session: Session, user_id: UUID) -> Recipient | None:
    """Find a recipient using their Auth user ID."""

    statement = select(Recipient).where(
        Recipient.user_id == user_id,
    )

    return session.scalar(statement)


def upsert_recipient(
    session: Session,
    user_id: UUID,
    email: str,
    display_name: str | None,
    event_at: datetime,
    status: str = "active",
) -> None:
    """Insert a recipient or update it for a newer event."""

    statement = insert(Recipient).values(
        user_id=user_id,
        email=email,
        display_name=display_name,
        status=status,
        last_event_at=event_at,
    )

    statement = statement.on_conflict_do_update(
        index_elements=["user_id"],
        set_={
            "email": statement.excluded.email,
            "display_name": statement.excluded.display_name,
            "status": statement.excluded.status,
            "last_event_at": statement.excluded.last_event_at,
            "updated_at": func.now(),
        },
        where=(
            (Recipient.status != "deleted")
            & or_(
                Recipient.last_event_at.is_(None),
                Recipient.last_event_at < event_at,
            )
        ),
    )

    session.execute(statement)


def delete_recipient(session: Session, user_id: UUID, event_at: datetime) -> None:
    """Deactivate a recipient and erase personal information.

    Keep the user ID and event timestamp to prevent older events
    from recreating a deleted recipient.
    """

    statement = insert(Recipient).values(
        user_id=user_id,
        email=None,
        display_name=None,
        status="deleted",
        last_event_at=event_at,
    )

    statement = statement.on_conflict_do_update(
        index_elements=["user_id"],
        set_={
            "email": None,
            "display_name": None,
            "status": "deleted",
            "last_event_at": event_at,
            "updated_at": func.now(),
        },
        where=or_(
            Recipient.last_event_at.is_(None),
            Recipient.last_event_at < event_at,
        ),
    )

    session.execute(statement)
