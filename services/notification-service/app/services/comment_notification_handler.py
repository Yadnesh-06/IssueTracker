from uuid import UUID

from common.events import EventEnvelope
from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.services.notification_recipient_service import (
    select_notification_recipients,
)


def handle_comment_notification_event(
    session: Session,
    event: EventEnvelope,
) -> None:
    """Create comment and mention notifications for eligible users."""

    if event.version != 1:
        raise ValueError(
            f"Unsupported event version: {event.version}"
        )

    if event.type != "comment.added":
        raise ValueError(
            f"Unsupported comment event: {event.type}"
        )

    payload = event.payload

    issue_id = UUID(payload["issue_id"])
    issue_key = payload["key"]
    comment_id = UUID(payload["comment_id"])
    actor_id = UUID(payload["author_id"])

    if not isinstance(issue_key, str) or not issue_key.strip():
        raise TypeError("Invalid issue key")

    raw_mentions = payload.get("mentioned_user_ids", [])

    if not isinstance(raw_mentions, list):
        raise TypeError("mentioned_user_ids must be a list")

    mentioned_user_ids = {
        UUID(user_id)
        for user_id in raw_mentions
    }
    raw_project_members = payload.get("project_member_ids", [])
    if not isinstance(raw_project_members, list):
        raise TypeError("project_member_ids must be a list")
    project_member_ids = {UUID(user_id) for user_id in raw_project_members}

    # US-042 watchers + US-043 active recipient filtering.
    recipient_ids = select_notification_recipients(
        session=session,
        issue_id=issue_id,
        actor_id=actor_id,
        mentioned_user_ids=mentioned_user_ids,
        additional_user_ids=project_member_ids,
    )

    for recipient_id in recipient_ids:
        is_mentioned = recipient_id in mentioned_user_ids

        notification = Notification(
            recipient_id=recipient_id,
            type="mention" if is_mentioned else "comment",
            issue_id=issue_id,
            issue_key=issue_key,
            actor_id=actor_id,
            data={
                "comment_id": str(comment_id),
            },
        )

        session.add(notification)
