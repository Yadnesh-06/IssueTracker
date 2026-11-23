import json
import logging
import os
import re
from datetime import UTC, datetime
from uuid import UUID

import pika
from common.events import build_event
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TimelineEntry

logger = logging.getLogger(__name__)

EXCHANGE_NAME = "tracker.events"


class CommentNotFoundError(Exception):
    pass


class CommentNotOwnedError(Exception):
    pass


_MENTION_PATTERN = re.compile(
    r"@\[([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\]"
)


def extract_mentioned_user_ids(body: str) -> list[str]:
    """Return unique canonical UUIDs from @[user-id] comment tokens."""
    return list(dict.fromkeys(
        str(UUID(match)) for match in _MENTION_PATTERN.findall(body)
    ))


def create_comment(
    session: Session,
    *,
    issue_id: UUID,
    actor_id: UUID,
    body: str,
) -> TimelineEntry:
    entry = TimelineEntry(
        issue_id=issue_id,
        entry_type="comment",
        actor_id=actor_id,
        body=body,
        data={"mentioned_user_ids": extract_mentioned_user_ids(body)},
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


def get_comment(session: Session, comment_id: UUID) -> TimelineEntry:
    entry = session.scalar(
        select(TimelineEntry).where(
            TimelineEntry.id == comment_id,
            TimelineEntry.entry_type == "comment",
            TimelineEntry.deleted_at.is_(None),
        )
    )
    if entry is None:
        raise CommentNotFoundError
    return entry


def _require_owner(entry: TimelineEntry, actor_id: UUID) -> None:
    if entry.actor_id != actor_id:
        raise CommentNotOwnedError


def update_comment(
    session: Session,
    *,
    comment_id: UUID,
    actor_id: UUID,
    body: str,
) -> TimelineEntry:
    entry = get_comment(session, comment_id)
    _require_owner(entry, actor_id)
    entry.body = body
    entry.data = {"mentioned_user_ids": extract_mentioned_user_ids(body)}
    entry.edited_at = datetime.now(UTC)
    session.commit()
    session.refresh(entry)
    return entry


def delete_comment(
    session: Session,
    *,
    comment_id: UUID,
    actor_id: UUID,
) -> None:
    entry = get_comment(session, comment_id)
    _require_owner(entry, actor_id)
    entry.deleted_at = datetime.now(UTC)
    session.commit()


def publish_comment_added(
    comment: TimelineEntry,
    issue_key: str,
    project_member_ids: list[str] | None = None,
) -> None:
    rabbitmq_url = os.getenv("RABBITMQ_URL")

    if not rabbitmq_url:
        raise RuntimeError("RABBITMQ_URL is not configured")

    event = build_event(
        type="comment.added",
        payload={
            "comment_id": str(comment.id),
            "issue_id": str(comment.issue_id),
            "author_id": str(comment.actor_id),
            "key": issue_key,
            "body": comment.body,
            "mentioned_user_ids": (getattr(comment, "data", None) or {}).get("mentioned_user_ids", []),
            "project_member_ids": project_member_ids or [],
        },
    )

    connection = pika.BlockingConnection(
        pika.URLParameters(rabbitmq_url)
    )

    try:
        channel = connection.channel()
        channel.exchange_declare(
            exchange=EXCHANGE_NAME,
            exchange_type="topic",
            durable=True,
        )
        channel.confirm_delivery()
        channel.basic_publish(
            exchange=EXCHANGE_NAME,
            routing_key=event.type,
            body=json.dumps(
                event.model_dump(mode="json"),
                separators=(",", ":"),
            ),
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=2,
                message_id=str(event.event_id),
            ),
            mandatory=True,
        )
    finally:
        if connection.is_open:
            connection.close()


def publish_comment_added_best_effort(
    comment: TimelineEntry,
    issue_key: str,
    project_member_ids: list[str] | None = None,
) -> None:
    try:
        publish_comment_added(comment, issue_key, project_member_ids)
    except Exception:
        logger.exception(
            "Failed to publish comment.added event for comment %s",
            comment.id,
        )
