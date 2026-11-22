import logging
import os
import signal
import time

import pika
from common.events import EventEnvelope
from pydantic import ValidationError

from app.core.database import SessionLocal
from app.services.timeline_service import process_issue_event

logger = logging.getLogger(__name__)

QUEUE_NAME = "activity.issue-events"
RETRY_DELAYS = (1, 2, 4)

channel = None


def stop_worker(*_args):
    logger.info("Shutdown signal received")

    if channel is not None and channel.is_open:
        channel.stop_consuming()


def process_message(ch, method, properties, body):
    try:
        event = EventEnvelope.model_validate_json(body)
        if event.type in {"issue.created", "issue.updated", "issue.deleted"} and event.version != 1:
            raise ValueError(f"Unsupported {event.type} version: {event.version}")
    except (ValidationError, ValueError) as exc:
        logger.warning("Rejecting invalid event envelope: %s", exc)
        ch.basic_reject(
            delivery_tag=method.delivery_tag,
            requeue=False,
        )
        return

    request_id = event.meta.request_id

    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            if SessionLocal is None:
                raise RuntimeError("Activity database is not configured")

            with SessionLocal() as session, session.begin():
                handled = process_issue_event(
                    session=session,
                    event_id=event.event_id,
                    event_type=event.type,
                    occurred_at=event.occurred_at,
                    payload=event.payload,
                )

            if not handled:
                logger.warning(
                    "Ignoring unsupported event type '%s' (request_id=%s)",
                    event.type,
                    request_id,
                )

            ch.basic_ack(delivery_tag=method.delivery_tag)

            logger.info(
                "Processed event type=%s event_id=%s request_id=%s",
                event.type,
                event.event_id,
                request_id,
            )
            return

        except Exception:
            logger.exception(
                "Event processing failed (attempt=%s, event_id=%s, request_id=%s)",
                attempt + 1,
                event.event_id,
                request_id,
            )

            if attempt < len(RETRY_DELAYS):
                delay = RETRY_DELAYS[attempt]
                logger.info("Retrying event in %s seconds", delay)
                time.sleep(delay)

    logger.error(
        "Rejecting event after retries (event_id=%s, request_id=%s)",
        event.event_id,
        request_id,
    )
    ch.basic_reject(
        delivery_tag=method.delivery_tag,
        requeue=False,
    )


def main():
    global channel

    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    rabbitmq_url = os.getenv("RABBITMQ_URL")

    if not rabbitmq_url:
        raise RuntimeError("RABBITMQ_URL must be configured")

    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL must be configured")

    signal.signal(signal.SIGTERM, stop_worker)
    signal.signal(signal.SIGINT, stop_worker)

    connection = pika.BlockingConnection(
        pika.URLParameters(rabbitmq_url)
    )

    try:
        channel = connection.channel()
        channel.basic_qos(prefetch_count=10)

        channel.basic_consume(
            queue=QUEUE_NAME,
            on_message_callback=process_message,
            auto_ack=False,
        )

        logger.info("Activity worker consuming from %s", QUEUE_NAME)
        channel.start_consuming()

    finally:
        if connection.is_open:
            connection.close()

        channel = None
        logger.info("Activity worker stopped")


if __name__ == "__main__":
    main()
