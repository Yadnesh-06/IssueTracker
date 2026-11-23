import json
import logging
import os
import signal
import time
from datetime import UTC, datetime

import pika
from common.events import EventEnvelope
from sqlalchemy import select

from app.database import SessionLocal
from app.models.outbox import OutboxEvent

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)

EXCHANGE_NAME = "tracker.events"
POLL_INTERVAL_SECONDS = 2
RETRY_INTERVAL_SECONDS = 5

running = True

def stop_worker(*_args):
    global running
    running = False

def get_pending_event(session):
    statement = (
        select(OutboxEvent)
        .where(OutboxEvent.published_at.is_(None))
        .order_by(OutboxEvent.created_at, OutboxEvent.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )

    return session.scalar(statement)

def create_connection():
    rabbitmq_url = os.getenv("RABBITMQ_URL")

    if not rabbitmq_url:
        raise RuntimeError("RABBITMQ_URL must be configured")

    parameters = pika.URLParameters(rabbitmq_url)
    parameters.socket_timeout = 5
    parameters.blocked_connection_timeout = 10

    return pika.BlockingConnection(parameters)

def publish_event(channel, event):
    # Validate the stored envelope without regenerating it.
    envelope = EventEnvelope.model_validate(event.payload)

    if (
        envelope.event_id != event.event_id
        or envelope.type != event.type
    ):
        raise ValueError("Outbox event metadata mismatch")

    # Publish the original stored envelope.
    message_body = json.dumps(
        event.payload,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

    channel.basic_publish(
        exchange=EXCHANGE_NAME,
        routing_key=event.type,
        body=message_body,
        properties=pika.BasicProperties(
            content_type="application/json",
            delivery_mode=2,
            message_id=str(event.event_id),
        ),
        mandatory=True,
    )


def publish_pending_event(channel):
    with SessionLocal() as session:
        event_id = None
        event_type = None

        try:
            event = get_pending_event(session)

            if event is None:
                session.rollback()
                return False

            event_id = event.event_id
            event_type = event.type

            publish_event(channel, event)

            # Mark published only after RabbitMQ confirmation.
            event.published_at = datetime.now(UTC)

            session.commit()

            logger.info(
                "Published outbox event event_id=%s type=%s",
                event_id,
                event_type,
            )

            return True

        except Exception:
            session.rollback()

            logger.exception(
                "Failed to publish outbox event event_id=%s type=%s",
                event_id,
                event_type,
            )

            raise

def run_worker():
    logger.info("Auth outbox publisher starting")

    while running:
        connection = None

        try:
            connection = create_connection()
            channel = connection.channel()

            # Ensure the configured exchange already exists.
            channel.exchange_declare(
                exchange=EXCHANGE_NAME,
                passive=True,
            )

            # Enable broker publisher confirmations.
            channel.confirm_delivery()

            logger.info("Auth publisher connected to RabbitMQ")

            while running:
                published = publish_pending_event(channel)

                if not published:
                    time.sleep(POLL_INTERVAL_SECONDS)

        except (
            pika.exceptions.AMQPError,
            OSError,
            RuntimeError,
            ValueError,
        ):
            logger.exception("Auth publisher encountered an error")

            if running:
                time.sleep(RETRY_INTERVAL_SECONDS)

        except Exception:
            logger.exception("Unexpected Auth publisher failure")

            if running:
                time.sleep(RETRY_INTERVAL_SECONDS)

        finally:
            if connection is not None:
                try:
                    if connection.is_open:
                        connection.close()
                except Exception:
                    logger.exception("Failed to close RabbitMQ connection")

    logger.info("Auth outbox publisher stopped")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop_worker)
    signal.signal(signal.SIGINT, stop_worker)

    run_worker()