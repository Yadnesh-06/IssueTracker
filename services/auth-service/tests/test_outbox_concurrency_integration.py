import uuid
from datetime import UTC, datetime

from app.database import engine
from app.models.outbox import OutboxEvent
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session


def test_concurrent_workers_do_not_claim_same_event():

    event_id = uuid.uuid4()

    envelope = {
        "event_id": str(event_id),
        "type": "user.registered",
        "version": 1,
        "occurred_at": datetime.now(UTC).isoformat(),
        "payload": {
            "user_id": str(uuid.uuid4()),
            "username": "testuser01",
        },
        "meta": {
            "request_id": "concurrency-test",
        },
    }

    try:
        # Safety check: never insert into the application DB.
        with engine.connect() as connection:
            database_name = connection.scalar(
                text("SELECT current_database()")
            )

            assert database_name == "auth_test_db"

        # Create one committed unpublished test event.
        with Session(engine) as session:
            event = OutboxEvent(
                event_id=event_id,
                type="user.registered",
                payload=envelope,
                published_at=None,
            )

            session.add(event)
            session.commit()

        statement = (
            select(OutboxEvent)
            .where(
                OutboxEvent.event_id == event_id,
                OutboxEvent.published_at.is_(None),
            )
            .with_for_update(skip_locked=True)
        )

        # Two separate sessions simulate two workers.
        with Session(engine) as worker_a, Session(engine) as worker_b:

            # Worker A claims the event.
            claimed_a = worker_a.scalar(statement)

            assert claimed_a is not None
            assert claimed_a.event_id == event_id

            # Worker B must skip the locked row.
            claimed_b = worker_b.scalar(statement)

            assert claimed_b is None

            # Worker A releases its lock without
            # marking the event as published.
            worker_a.rollback()

            # Worker B can now claim the event.
            claimed_b_after_release = (
                worker_b.scalar(statement)
            )

            assert claimed_b_after_release is not None
            assert (
                claimed_b_after_release.event_id
                == event_id
            )

            worker_b.rollback()

    finally:
        # Remove only the event created by this test.
        with engine.begin() as connection:
            connection.execute(delete(OutboxEvent).where(OutboxEvent.event_id == event_id))
