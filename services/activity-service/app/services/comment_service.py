import json
import logging
import os
from uuid import UUID

import pika
from common.events import build_event
from sqlalchemy.orm import Session

from app.models import TimelineEntry

logger = logging.getLogger(__name__)

EXCHANGE_NAME = "tracker.events"


def create_comment(
    session: Session,
    issue_id: UUID,
    actor_id: UUID,
    body: str,
) -> TimelineEntry:
    comment = TimelineEntry(
        issue_id=issue_id,
        entry_type="comment",
        actor_id=actor_id,
        body=body,
        data={},
    )

    session.add(comment)
    session.commit()
    session.refresh(comment)

    return comment


def publish_comment_added(comment: TimelineEntry) -> None:
    rabbitmq_url = os.getenv("RABBITMQ_URL")

    if not rabbitmq_url:
        raise RuntimeError("RABBITMQ_URL is not configured")

    event = build_event(
        type="comment.added",
        payload={
            "comment_id": str(comment.id),
            "issue_id": str(comment.issue_id),
            "actor_id": str(comment.actor_id),
            "body": comment.body,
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


def publish_comment_added_best_effort(comment: TimelineEntry) -> None:
    try:
        publish_comment_added(comment)
    except Exception:
        logger.exception(
            "Failed to publish comment.added event for comment %s",
            comment.id,
        )
