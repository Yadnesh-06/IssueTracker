from uuid import UUID

from common.events import EventEnvelope
from sqlalchemy.orm import Session

from app.repositories import recipient_repository


def handle_recipient_event(session: Session, event: EventEnvelope) -> None:
    """Maintain local recipients using Auth user events."""

    if event.version != 1:
        raise ValueError(
            f"Unsupported event version: {event.version}"
        )

    if event.type not in {
        "user.registered",
        "user.updated",
        "user.deleted",
    }:
        raise ValueError(
            f"Unsupported recipient event: {event.type}"
        )

    payload = event.payload
    user_id = UUID(payload["user_id"])

    if event.type == "user.deleted":
        recipient_repository.delete_recipient(
            session=session,
            user_id=user_id,
            event_at=event.occurred_at,
        )
        return

    email = payload["email"]
    display_name = payload.get("display_name")

    if not isinstance(email, str) or not email.strip():
        raise ValueError("Recipient email is required")

    if display_name is not None and not isinstance(display_name, str):
        raise ValueError("Invalid recipient display name")

    if event.type == "user.registered":
        status = "active"
    else:
        status = payload["status"]

    if status not in {"active", "disabled", "deleted"}:
        raise ValueError(f"Invalid user status: {status}")

    if status == "deleted":
        recipient_repository.delete_recipient(
            session=session,
            user_id=user_id,
            event_at=event.occurred_at,
        )
        return

    recipient_repository.upsert_recipient(
        session=session,
        user_id=user_id,
        email=email,
        display_name=display_name,
        event_at=event.occurred_at,
        status=status,
    )
