from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import DeletedIssue, TimelineEntry

# The pre-95e7aea producer used the authenticated caller as reporter and
# emitted this exact field set. Current events always carry an explicit actor.
LEGACY_CREATED_FIELDS = frozenset({
    "issue_id", "project_id", "key", "number", "type", "title", "description",
    "status", "priority", "reporter_id", "assignee_id", "parent_id", "labels",
    "story_points", "start_date", "due_date", "rank",
})

FIELD_ENTRY_TYPES = {
    "status": "status_changed",
    "assignee_id": None,
    "priority": "priority_changed",
    "sprint_id": "sprint_changed",
    "labels": "labels_changed",
    "story_points": "story_points_changed",
    "due_date": "due_date_changed",
    "start_date": "start_date_changed",
    "links": None,
}


def _as_uuid(value: str | UUID) -> UUID:
    return value if isinstance(value, UUID) else UUID(value)


def _insert_entry(session: Session, values: dict[str, Any]) -> None:
    statement = (
        insert(TimelineEntry)
        .values(**values)
        .on_conflict_do_nothing()
    )
    session.execute(statement)


def handle_issue_created(
    session: Session,
    event_id: UUID,
    occurred_at: Any,
    payload: dict[str, Any],
) -> None:
    issue_id = _as_uuid(payload["issue_id"])
    actor_field = "reporter_id" if payload.keys() == LEGACY_CREATED_FIELDS else "actor_id"
    actor_id = _as_uuid(payload[actor_field])

    values = {
        "issue_id": issue_id,
        "entry_type": "created",
        "actor_id": actor_id,
        "event_id": f"{event_id}:0",
        "created_at": occurred_at,
        "data": {
            "key": payload["key"],
            "type": payload["type"],
            "title": payload["title"],
            "parent_id": payload.get("parent_id"),
            **(
                {"parent_key": payload["parent_key"]}
                if payload.get("parent_key") is not None
                else {}
            ),
        },
    }

    _insert_entry(session, values)


def _map_change(
    field: str,
    old_value: Any,
    new_value: Any,
) -> tuple[str, dict[str, Any]] | list[tuple[str, dict[str, Any]]] | None:
    if field == "assignee_id":
        entry_type = "assigned" if new_value is not None else "unassigned"
        return entry_type, {"from": old_value, "to": new_value}

    if field == "links":
        old_links = old_value or []
        new_links = new_value or []

        old_keys = {
            item.get("key") if isinstance(item, dict) else item
            for item in old_links
        }
        new_keys = {
            item.get("key") if isinstance(item, dict) else item
            for item in new_links
        }

        added = sorted(str(key) for key in new_keys - old_keys if key is not None)
        removed = sorted(str(key) for key in old_keys - new_keys if key is not None)

        entries = []
        if added:
            entries.append(("link_added", {"keys": added}))
        if removed:
            entries.append(("link_removed", {"keys": removed}))

        return entries

    if field == "description":
        return "field_changed", {"field": field}

    entry_type = FIELD_ENTRY_TYPES.get(field)
    if entry_type is not None:
        return entry_type, {"from": old_value, "to": new_value}

    if field in {"title", "type"}:
        return "field_changed", {
            "field": field,
            "from": old_value,
            "to": new_value,
        }

    return None


def handle_issue_updated(
    session: Session,
    event_id: UUID,
    occurred_at: Any,
    payload: dict[str, Any],
) -> None:
    issue_id = _as_uuid(payload["issue_id"])
    actor_id = _as_uuid(payload["actor_id"])

    for index, change in enumerate(payload.get("changes", [])):
        mapped = _map_change(
            change["field"],
            change.get("from"),
            change.get("to"),
        )

        if mapped is None:
            continue

        mapped_entries = mapped if (
            isinstance(mapped, list)
        ) else [mapped]

        for entry_index, (entry_type, data) in enumerate(mapped_entries):
            entry_id = f"{event_id}:{index}"
            if len(mapped_entries) > 1:
                entry_id = f"{entry_id}:{entry_index}"

            _insert_entry(
                session,
                {
                    "issue_id": issue_id,
                    "entry_type": entry_type,
                    "actor_id": actor_id,
                    "event_id": entry_id,
                    "created_at": occurred_at,
                    "data": data,
                },
            )


def handle_issue_deleted(
    session: Session,
    issue_id: UUID,
) -> None:
    session.execute(
        insert(DeletedIssue).values(issue_id=issue_id).on_conflict_do_nothing()
    )
    session.execute(
        delete(TimelineEntry).where(
            TimelineEntry.issue_id == issue_id
        )
    )


def process_issue_event(
    session: Session,
    event_id: UUID,
    event_type: str,
    occurred_at: Any,
    payload: dict[str, Any],
) -> bool:
    if event_type not in {"issue.created", "issue.updated", "issue.deleted"}:
        return False

    issue_id = _as_uuid(payload["issue_id"])
    # All worker mutations for this issue share a transaction-scoped lock.
    # At READ COMMITTED the next statement sees any deletion that held it.
    lock_key = int.from_bytes(issue_id.bytes[:8], byteorder="big", signed=True)
    session.execute(select(func.pg_advisory_xact_lock(lock_key)))

    if event_type == "issue.deleted":
        handle_issue_deleted(session, issue_id)
        return True

    if session.scalar(select(DeletedIssue.issue_id).where(DeletedIssue.issue_id == issue_id)):
        return True

    if event_type == "issue.created":
        handle_issue_created(session, event_id, occurred_at, payload)
    else:
        handle_issue_updated(session, event_id, occurred_at, payload)

    return True
