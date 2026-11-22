import base64
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.models import TimelineEntry


def encode_cursor(created_at: datetime, entry_id: UUID) -> str:
    value = f"{created_at.isoformat()}|{entry_id}"
    encoded = base64.urlsafe_b64encode(value.encode("utf-8"))
    return encoded.decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        padding = "=" * (-len(cursor) % 4)
        decoded = base64.b64decode(
            cursor + padding,
            altchars=b"-_",
            validate=True,
        ).decode("utf-8")

        timestamp, entry_id = decoded.rsplit("|", 1)
        created_at = datetime.fromisoformat(timestamp)
        parsed_id = UUID(entry_id)

        if created_at.tzinfo is None or created_at.utcoffset() is None:
            raise ValueError("Cursor timestamp must include a timezone")

        return created_at, parsed_id

    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Invalid activity cursor") from exc


def get_activity(
    session: Session,
    issue_id: UUID,
    *,
    filter_by: str = "all",
    order: str = "asc",
    limit: int = 20,
    cursor: str | None = None,
) -> tuple[list[TimelineEntry], str | None, int | None]:
    statement = select(TimelineEntry).where(
        TimelineEntry.issue_id == issue_id,
        TimelineEntry.deleted_at.is_(None),
    )

    if filter_by == "comments":
        statement = statement.where(TimelineEntry.entry_type == "comment")
    elif filter_by == "worklog":
        statement = statement.where(TimelineEntry.entry_type == "worklog")
    elif filter_by == "history":
        statement = statement.where(
            TimelineEntry.entry_type.notin_(("comment", "worklog"))
        )

    worklog_total_minutes = None

    if filter_by == "worklog":
        total_statement = select(
            func.coalesce(
                func.sum(TimelineEntry.data["minutes"].as_integer()),
                0,
            )
        ).where(
            TimelineEntry.issue_id == issue_id,
            TimelineEntry.entry_type == "worklog",
            TimelineEntry.deleted_at.is_(None),
        )
        worklog_total_minutes = session.scalar(total_statement) or 0

    if cursor is not None:
        cursor_created_at, cursor_id = decode_cursor(cursor)
        comparison = tuple_(
            TimelineEntry.created_at,
            TimelineEntry.id,
        )

        if order == "asc":
            statement = statement.where(
                comparison > tuple_(cursor_created_at, cursor_id)
            )
        else:
            statement = statement.where(
                comparison < tuple_(cursor_created_at, cursor_id)
            )

    if order == "asc":
        statement = statement.order_by(
            TimelineEntry.created_at.asc(),
            TimelineEntry.id.asc(),
        )
    else:
        statement = statement.order_by(
            TimelineEntry.created_at.desc(),
            TimelineEntry.id.desc(),
        )

    rows = list(session.scalars(statement.limit(limit + 1)).all())

    has_more = len(rows) > limit
    items = rows[:limit]

    next_cursor = None
    if has_more and items:
        last_item = items[-1]
        next_cursor = encode_cursor(last_item.created_at, last_item.id)

    return items, next_cursor, worklog_total_minutes
