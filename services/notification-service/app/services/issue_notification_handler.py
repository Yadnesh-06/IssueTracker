from uuid import UUID

from common.events import EventEnvelope
from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.services.notification_recipient_service import (
    select_notification_recipients,
)


def handle_issue_notification_event(session: Session, event: EventEnvelope) -> None:
    """Create notifications for assignment and status changes."""

    if event.version != 1:
        raise ValueError(
            f"Unsupported event version: {event.version}"
        )

    if event.type != "issue.updated":
        raise ValueError(
            f"Unsupported issue notification event: {event.type}"
        )

    payload = event.payload

    issue_id = UUID(payload["issue_id"])
    issue_key = payload["key"]
    actor_id = UUID(payload["actor_id"])

    if not isinstance(issue_key, str) or not issue_key:
        raise ValueError("Invalid issue key")

    changes = payload["changes"]

    if not isinstance(changes, list):
        raise TypeError("Invalid issue changes")

    # Map each user to one notification type and its data.
    notifications_by_user = {}

    for change in changes:
        field = change["field"]

        if field == "status":
            old_status = change.get("from")
            new_status = change.get("to")

            if old_status == new_status:
                continue

            watcher_ids = select_notification_recipients(
                session=session,
                issue_id=issue_id,
                actor_id=actor_id,
            )

            for user_id in watcher_ids:
                notifications_by_user.setdefault(
                    user_id,
                    (
                        "status_changed",
                        {
                            "from": old_status,
                            "to": new_status,
                        },
                    ),
                )

        elif field == "assignee_id":
            old_assignee = change.get("from")
            new_assignee = change.get("to")

            if old_assignee == new_assignee:
                continue

            if new_assignee is None:
                continue

            assignee_id = UUID(new_assignee)

            assignee_ids = select_notification_recipients(
                session=session,
                issue_id=issue_id,
                actor_id=actor_id,
                mentioned_user_ids={assignee_id},
                include_watchers=True,
            )

            for user_id in assignee_ids:
                # Assignment takes priority if both fields changed.
                notifications_by_user[user_id] = (
                    "assigned",
                    {
                        "from": old_assignee,
                        "to": new_assignee,
                    },
                )

    for recipient_id, (notification_type, data) in (
        notifications_by_user.items()
    ):
        notification = Notification(
            recipient_id=recipient_id,
            type=notification_type,
            issue_id=issue_id,
            issue_key=issue_key,
            actor_id=actor_id,
            data=data,
        )

        session.add(notification)