from uuid import UUID

from common.events import EventEnvelope
from sqlalchemy.orm import Session

from app.repositories import watcher_repository


def handle_watcher_event(
    session: Session,
    event: EventEnvelope,
) -> None:
    """Register automatic watchers from issue events."""

    if event.version != 1:
        raise ValueError(f"Unsupported event version: {event.version}")

    if event.type == "issue.created":
        _handle_issue_created(session, event.payload)

    elif event.type == "issue.updated":
        _handle_issue_updated(session, event.payload)


def _handle_issue_created(
    session: Session,
    payload: dict,
) -> None:
    issue_id = UUID(payload["issue_id"])
    reporter_id = UUID(payload["reporter_id"])

    watcher_repository.add_watcher(
        session,
        issue_id,
        reporter_id,
    )

    assignee_id = payload.get("assignee_id")

    if assignee_id is not None:
        watcher_repository.add_watcher(
            session,
            issue_id,
            UUID(assignee_id),
        )


def _handle_issue_updated(
    session: Session,
    payload: dict,
) -> None:
    issue_id = UUID(payload["issue_id"])

    for change in payload["changes"]:
        if change["field"] != "assignee_id":
            continue

        new_assignee = change.get("to")

        if new_assignee is not None:
            watcher_repository.add_watcher(
                session,
                issue_id,
                UUID(new_assignee),
            )
