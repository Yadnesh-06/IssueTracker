import os
import subprocess
import sys
import uuid
from unittest.mock import patch

import pika
import pytest
from app.core.config import get_settings
from app.models.outbox import OutboxEvent
from app.models.user import User
from app.schemas.user import UserRegisterRequest
from app.services.user_service import register_user
from app.worker import publish_pending_event
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker


def test_auth_registration_reaches_notification():
    rabbitmq_url = os.getenv("US053_RABBITMQ_URL")
    notify_url = os.getenv("US053_NOTIFY_DATABASE_URL")

    if not rabbitmq_url or not notify_url:
        pytest.skip("US-053 integration environment not configured")

    parameters = pika.URLParameters(rabbitmq_url)

    if (
        parameters.virtual_host != "us053_test"
        or parameters.host not in ("localhost", "127.0.0.1")
        or parameters.port != 5673
    ):
        pytest.fail("RabbitMQ must use isolated test virtual host")

    auth_url = make_url(
        get_settings().DATABASE_URL
    ).set(database="auth_test_db")

    notify_db_url = make_url(notify_url)

    if (
        auth_url.database != "auth_test_db"
        or notify_db_url.database != "notify_test_db"
    ):
        pytest.fail("Integration test must use test databases")

    auth_engine = create_engine(auth_url, pool_pre_ping=True)
    notify_engine = create_engine(
        notify_db_url,
        pool_pre_ping=True,
    )

    connection = None
    user_id = None
    event_id = None
    queue_name = f"us053.e2e.{uuid.uuid4().hex}"

    try:
        with auth_engine.connect() as db:
            assert db.scalar(
                text("SELECT current_database()")
            ) == "auth_test_db"

        with notify_engine.connect() as db:
            assert db.scalar(
                text("SELECT current_database()")
            ) == "notify_test_db"

        connection = pika.BlockingConnection(parameters)
        channel = connection.channel()

        channel.exchange_declare(
            exchange="tracker.events",
            exchange_type="topic",
            durable=True,
        )

        channel.queue_declare(
            queue=queue_name,
            durable=False,
        )

        channel.queue_bind(
            queue=queue_name,
            exchange="tracker.events",
            routing_key="user.*",
        )

        suffix = uuid.uuid4().hex[:12]

        # Generate a real event through Auth business logic.
        with Session(auth_engine, expire_on_commit=False) as session:
            user = register_user(
                session,
                UserRegisterRequest(
                    username=f"us053_{suffix}",
                    email=f"us053_{suffix}@example.com",
                    password="TestPassword123!",
                    display_name="Example Recipient",
                ),
            )

            user_id = user.id

            event = session.scalar(
                select(OutboxEvent).where(
                    OutboxEvent.type == "user.registered",
                    OutboxEvent.payload["payload"][
                        "user_id"
                    ].astext == str(user_id),
                )
            )

            assert event is not None
            assert event.published_at is None

            event_id = event.event_id
            original_envelope = event.payload

        session_factory = sessionmaker(
            bind=auth_engine,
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

        channel.confirm_delivery()

        # Publish the actual Auth-generated outbox event.
        with (
            patch("app.worker.SessionLocal", session_factory),
            patch(
                "app.worker.get_pending_event",
                side_effect=select_test_event,
            ),
        ):
            assert publish_pending_event(channel) is True

        # Process the broker-delivered message using the
        # actual Notification worker message handler,
        # in a separate Python process.
        consumer_code = """
import os
import pika
from app.worker import process_message

connection = pika.BlockingConnection(
    pika.URLParameters(os.environ["US053_RABBITMQ_URL"])
)

try:
    channel = connection.channel()
    method, properties, body = channel.basic_get(
        queue=os.environ["US053_E2E_QUEUE"],
        auto_ack=False,
    )

    assert method is not None, "No event received"
    assert properties.message_id == os.environ["US053_EVENT_ID"]

    process_message(channel, method, properties, body)
finally:
    if connection.is_open:
        connection.close()
"""

        child_env = os.environ.copy()
        child_env["DATABASE_URL"] = notify_url
        child_env["US053_E2E_QUEUE"] = queue_name
        child_env["US053_EVENT_ID"] = str(event_id)
        child_env["PYTHONPATH"] = os.pathsep.join(
            [
                os.path.abspath("shared"),
                os.path.abspath(
                    "services/notification-service"
                ),
            ]
        )

        result = subprocess.run(
            [sys.executable, "-c", consumer_code],
            env=child_env,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )

        assert result.returncode == 0, result.stderr

        # Verify that Notification committed the recipient.
        with notify_engine.connect() as db:
            recipient = db.execute(
                text(
                    """
                    SELECT email, display_name, status
                    FROM recipients
                    WHERE user_id = :user_id
                    """
                ),
                {"user_id": user_id},
            ).one_or_none()

            assert recipient is not None
            assert recipient.email == original_envelope[
                "payload"
            ]["email"]
            assert recipient.display_name == "Example Recipient"
            assert recipient.status == "active"

        # Verify that Auth marked its original event published.
        with Session(auth_engine) as session:
            stored_event = session.scalar(
                select(OutboxEvent).where(
                    OutboxEvent.event_id == event_id
                )
            )

            assert stored_event.published_at is not None
            assert stored_event.payload == original_envelope

    finally:
        if connection is not None:
            try:
                if connection.is_open:
                    connection.channel().queue_delete(
                        queue=queue_name
                    )
                    connection.close()
            finally:
                if connection.is_open:
                    connection.close()

        if user_id is not None:
            with notify_engine.begin() as db:
                db.execute(
                    text(
                        "DELETE FROM recipients WHERE user_id = :id"
                    ),
                    {"id": user_id},
                )

            with auth_engine.begin() as db:
                if event_id is not None:
                    db.execute(
                        delete(OutboxEvent).where(
                            OutboxEvent.event_id == event_id
                        )
                    )

                db.execute(
                    delete(User).where(User.id == user_id)
                )

        auth_engine.dispose()
        notify_engine.dispose()
