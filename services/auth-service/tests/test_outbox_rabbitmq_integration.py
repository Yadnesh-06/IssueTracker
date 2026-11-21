import json
import os
import uuid
from datetime import UTC, datetime
from unittest.mock import patch

import pika
import pytest
from app.core.config import get_settings
from app.models.outbox import OutboxEvent
from app.worker import publish_pending_event
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture
def integration_resources():
    rabbitmq_url = os.getenv("US053_RABBITMQ_URL")

    if not rabbitmq_url:
        pytest.skip("US053_RABBITMQ_URL is not configured")

    parameters = pika.URLParameters(rabbitmq_url)

    if (
        parameters.virtual_host != "us053_test"
        or parameters.host not in ("localhost", "127.0.0.1")
        or parameters.port != 5673
    ):
        pytest.fail("Integration test requires isolated RabbitMQ")

    database_url = make_url(
        get_settings().DATABASE_URL
    ).set(database="auth_test_db")

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
    )

    connection = None

    try:
        with engine.connect() as db_connection:
            database_name = db_connection.scalar(
                text("SELECT current_database()")
            )

            assert database_name == "auth_test_db"

        connection = pika.BlockingConnection(parameters)
        channel = connection.channel()

        channel.exchange_declare(
            exchange="tracker.events",
            exchange_type="topic",
            durable=True,
        )

        queue = channel.queue_declare(
            queue="",
            exclusive=True,
            auto_delete=True,
        )

        queue_name = queue.method.queue

        channel.queue_bind(
            exchange="tracker.events",
            queue=queue_name,
            routing_key="user.*",
        )

        yield engine, channel, queue_name

    finally:
        if connection is not None and connection.is_open:
            connection.close()

        engine.dispose()


@pytest.mark.parametrize(
    "event_type",
    [
        "user.registered",
        "user.updated",
        "user.deleted",
    ],
)
def test_outbox_event_reaches_rabbitmq(
    integration_resources,
    event_type,
):
    engine, channel, queue_name = integration_resources

    event_id = uuid.uuid4()
    user_id = uuid.uuid4()

    envelope = {
        "event_id": str(event_id),
        "type": event_type,
        "version": 1,
        "occurred_at": datetime.now(UTC).isoformat(),
        "payload": {
            "user_id": str(user_id),
            "username": "testuser01",
        },
        "meta": {
            "request_id": f"us053-{event_id}",
        },
    }

    session_factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    def select_test_event(session):
        statement = (
            select(OutboxEvent)
            .where(
                OutboxEvent.event_id == event_id,
                OutboxEvent.published_at.is_(None),
            )
            .with_for_update(skip_locked=True)
        )

        return session.scalar(statement)

    try:
        # Insert only our isolated test event.
        with Session(engine) as session:
            session.add(
                OutboxEvent(
                    event_id=event_id,
                    type=event_type,
                    payload=envelope,
                    published_at=None,
                )
            )

            session.commit()

        # Real RabbitMQ publisher confirmations.
        channel.confirm_delivery()

        # Use the real publisher and database session.
        # Limit event selection to this test's event ID.
        with (
            patch("app.worker.SessionLocal", session_factory),
            patch(
                "app.worker.get_pending_event",
                side_effect=select_test_event,
            ),
        ):
            published = publish_pending_event(channel)

        assert published is True

        # Read the actual message from RabbitMQ.
        method, properties, body = channel.basic_get(
            queue=queue_name,
            auto_ack=False,
        )

        assert method is not None
        assert method.routing_key == event_type

        received_envelope = json.loads(body)

        # Verify the entire stored envelope.
        assert received_envelope == envelope

        assert (
            received_envelope["event_id"]
            == str(event_id)
        )

        assert properties.delivery_mode == 2
        assert properties.content_type == "application/json"
        assert properties.message_id == str(event_id)

        channel.basic_ack(
            delivery_tag=method.delivery_tag
        )

        # Verify publication state in PostgreSQL.
        with Session(engine) as session:
            stored_event = session.scalar(
                select(OutboxEvent).where(
                    OutboxEvent.event_id == event_id
                )
            )

            assert stored_event is not None
            assert stored_event.published_at is not None
            assert stored_event.payload == envelope

    finally:
        # Delete only the event created by this test.
        with engine.begin() as db_connection:
            db_connection.execute(
                delete(OutboxEvent).where(
                    OutboxEvent.event_id == event_id
                )
            )


def test_unroutable_event_remains_pending_and_retries(
    integration_resources,
):
    engine, channel, queue_name = integration_resources

    event_id = uuid.uuid4()
    event_type = "user.registered"

    envelope = {
        "event_id": str(event_id),
        "type": event_type,
        "version": 1,
        "occurred_at": datetime.now(UTC).isoformat(),
        "payload": {
            "user_id": str(uuid.uuid4()),
            "email": "retry-test@example.com",
            "display_name": "Retry Test User",
        },
        "meta": {
            "request_id": f"us053-retry-{event_id}",
        },
    }

    session_factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    def select_test_event(session):
        return session.scalar(
            select(OutboxEvent)
            .where(
                OutboxEvent.event_id == event_id,
                OutboxEvent.published_at.is_(None),
            )
            .with_for_update(skip_locked=True)
        )

    try:
        with Session(engine) as session:
            session.add(
                OutboxEvent(
                    event_id=event_id,
                    type=event_type,
                    payload=envelope,
                    published_at=None,
                )
            )
            session.commit()

        channel.confirm_delivery()

        # Make the event unroutable inside the test vhost.
        channel.queue_unbind(
            queue=queue_name,
            exchange="tracker.events",
            routing_key="user.*",
        )

        # RabbitMQ returns an unroutable message when
        # mandatory=True and confirms are enabled.
        with (
            patch("app.worker.SessionLocal", session_factory),
            patch(
                "app.worker.get_pending_event",
                side_effect=select_test_event,
            ),
            pytest.raises(pika.exceptions.UnroutableError),
        ):
            publish_pending_event(channel)

        # Failed publication must not mark the event published.
        with Session(engine) as session:
            stored_event = session.scalar(
                select(OutboxEvent).where(
                    OutboxEvent.event_id == event_id
                )
            )

            assert stored_event is not None
            assert stored_event.published_at is None
            assert stored_event.payload == envelope

        # Restore the route so the same event can succeed.
        channel.queue_bind(
            queue=queue_name,
            exchange="tracker.events",
            routing_key="user.*",
        )

        with (
            patch("app.worker.SessionLocal", session_factory),
            patch(
                "app.worker.get_pending_event",
                side_effect=select_test_event,
            ),
        ):
            published = publish_pending_event(channel)

        assert published is True

        method, properties, body = channel.basic_get(
            queue=queue_name,
            auto_ack=False,
        )

        assert method is not None
        assert method.routing_key == event_type
        assert json.loads(body) == envelope
        assert properties.message_id == str(event_id)
        assert properties.delivery_mode == 2

        channel.basic_ack(
            delivery_tag=method.delivery_tag
        )

        with Session(engine) as session:
            stored_event = session.scalar(
                select(OutboxEvent).where(
                    OutboxEvent.event_id == event_id
                )
            )

            assert stored_event.published_at is not None
            assert stored_event.payload == envelope

    finally:
        # Remove only this test's outbox event.
        with engine.begin() as db_connection:
            db_connection.execute(
                delete(OutboxEvent).where(
                    OutboxEvent.event_id == event_id
                )
            )
