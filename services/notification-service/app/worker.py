import logging
import os
import signal
import time

import pika
from common.events import EventEnvelope
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database import engine
from app.repositories.processed_event_repository import claim_event
from app.services.comment_notification_handler import (
    handle_comment_notification_event,
)
from app.services.issue_notification_handler import (
    handle_issue_notification_event,
)
from app.services.recipient_event_handler import handle_recipient_event
from app.services.watcher_event_handler import handle_watcher_event

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)

QUEUE_NAME = "notification.events"

running = True


def stop_worker(*_args):
    global running
    running = False


def process_message(channel, method, properties, body):
    try:
        event = EventEnvelope.model_validate_json(body)

    except (ValidationError, ValueError):
        logger.exception("Invalid event envelope")
        channel.basic_reject(
            delivery_tag=method.delivery_tag,
            requeue=False,
        )
        return

    issue_events = {"issue.created", "issue.updated"}
    comment_events = {"comment.added"}
    user_events = {
        "user.registered",
        "user.updated",
        "user.deleted",
    }

    if event.type not in issue_events | comment_events | user_events:
        channel.basic_ack(
            delivery_tag=method.delivery_tag,
        )
        return

    if engine is None:
        raise RuntimeError("DATABASE_URL must be configured")

    try:
        with Session(engine) as session:
            # Both issue updates and comments create notifications.
            # Claim their event IDs before processing.
            if event.type in {"issue.updated", "comment.added"} and not claim_event(
                session=session,
                event_id=event.event_id,
            ):
                logger.info(
                    "Skipping duplicate notification event: %s",
                    event.event_id,
                )
                channel.basic_ack(
                    delivery_tag=method.delivery_tag,
                )
                return

            if event.type in issue_events:
                handle_watcher_event(session, event)

                if event.type == "issue.updated":
                    handle_issue_notification_event(
                        session,
                        event,
                    )

            elif event.type == "comment.added":
                handle_comment_notification_event(
                    session,
                    event,
                )

            else:
                handle_recipient_event(session, event)

            # Persist notifications and event claim atomically.
            session.commit()

    except (ValueError, KeyError, TypeError):
        logger.exception(
            "Invalid notification event: %s",
            event.event_id,
        )
        channel.basic_reject(
            delivery_tag=method.delivery_tag,
            requeue=False,
        )
        return

    except Exception:
        logger.exception(
            "Failed to process notification event: %s",
            event.event_id,
        )
        channel.basic_nack(
            delivery_tag=method.delivery_tag,
            requeue=True,
        )
        time.sleep(1)
        return

    channel.basic_ack(
        delivery_tag=method.delivery_tag,
    )

    logger.info(
        "Processed notification event: %s (%s)",
        event.type,
        event.event_id,
    )


def run_worker():
    rabbitmq_url = os.getenv("RABBITMQ_URL")

    if not rabbitmq_url:
        raise RuntimeError("RABBITMQ_URL must be configured")

    if engine is None:
        raise RuntimeError("DATABASE_URL must be configured")

    parameters = pika.URLParameters(rabbitmq_url)

    connection = pika.BlockingConnection(parameters)

    try:
        channel = connection.channel()

        # The queue is already defined in RabbitMQ configuration.
        channel.queue_declare(
            queue=QUEUE_NAME,
            passive=True,
        )

        channel.basic_qos(prefetch_count=1)

        channel.basic_consume(
            queue=QUEUE_NAME,
            on_message_callback=process_message,
            auto_ack=False,
        )

        logger.info(
            "Notification worker consuming queue: %s",
            QUEUE_NAME,
        )

        while running:
            connection.process_data_events(time_limit=1)

    finally:
        if connection.is_open:
            connection.close()

        logger.info("Notification worker stopped")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop_worker)
    signal.signal(signal.SIGINT, stop_worker)

    run_worker()
