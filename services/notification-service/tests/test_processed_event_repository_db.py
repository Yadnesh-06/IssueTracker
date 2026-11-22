import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import sleep
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pika
import pytest
from app import worker
from app.models import Notification, ProcessedEvent, Recipient, Watcher
from app.repositories.processed_event_repository import claim_event
from app.services.notification_recipient_service import (
    select_notification_recipients,
)
from common.events import EventEnvelope, build_event
from sqlalchemy import delete, select
from sqlalchemy.orm import Session


@pytest.fixture
def db_session(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()

    session = Session(bind=connection)

    try:
        yield session
    finally:
        session.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()


def test_first_event_claim_succeeds(db_session):
    event_id = uuid4()

    assert claim_event(db_session, event_id) is True

    stored_event = db_session.get(
        ProcessedEvent,
        event_id,
    )

    assert stored_event is not None
    assert stored_event.event_id == event_id


def test_duplicate_event_claim_is_rejected(db_session):
    event_id = uuid4()

    assert claim_event(db_session, event_id) is True
    assert claim_event(db_session, event_id) is False

    stored_events = db_session.scalars(
        select(ProcessedEvent).where(ProcessedEvent.event_id == event_id)
    ).all()

    assert len(stored_events) == 1


def test_rolled_back_event_can_be_claimed_again(db_session):
    event_id = uuid4()

    savepoint = db_session.begin_nested()

    assert claim_event(db_session, event_id) is True

    savepoint.rollback()

    assert db_session.get(ProcessedEvent, event_id) is None

    assert claim_event(db_session, event_id) is True


def test_notification_and_event_claim_rollback_together(db_session):
    event_id = uuid4()
    notification_id = uuid4()

    savepoint = db_session.begin_nested()

    assert claim_event(db_session, event_id) is True

    notification = Notification(
        id=notification_id,
        recipient_id=uuid4(),
        type="status_changed",
        issue_id=uuid4(),
        issue_key="TEST-1",
        actor_id=uuid4(),
        data={
            "from": "todo",
            "to": "done",
        },
    )

    db_session.add(notification)
    db_session.flush()

    assert db_session.get(Notification, notification_id) is not None

    # Simulate a failure before transaction commit.
    savepoint.rollback()

    assert db_session.get(ProcessedEvent, event_id) is None
    assert db_session.get(Notification, notification_id) is None

    # RabbitMQ can safely retry this event.
    assert claim_event(db_session, event_id) is True


def test_concurrent_event_claims_only_one_succeeds(test_engine):
    event_id = uuid4()
    second_started = Event()

    def second_claim():
        with Session(test_engine) as session:
            second_started.set()
            result = claim_event(session, event_id)
            session.commit()
            return result

    try:
        with Session(test_engine) as first_session:
            assert claim_event(first_session, event_id) is True

            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(second_claim)

                assert second_started.wait(timeout=5)

                # The first transaction still owns the uncommitted claim.
                sleep(0.2)
                assert not future.done()

                first_session.commit()

                assert future.result(timeout=10) is False

        with Session(test_engine) as session:
            stored = session.scalars(
                select(ProcessedEvent).where(ProcessedEvent.event_id == event_id)
            ).all()

            assert len(stored) == 1

    finally:
        with Session(test_engine) as cleanup:
            cleanup.execute(
                delete(ProcessedEvent).where(ProcessedEvent.event_id == event_id)
            )
            cleanup.commit()


def test_real_database_excludes_inactive_recipients(db_session):
    issue_id = uuid4()
    actor_id = uuid4()
    active_user = uuid4()
    inactive_user = uuid4()
    mentioned_user = uuid4()

    db_session.add_all(
        [
            Recipient(user_id=active_user, status="active"),
            Recipient(user_id=inactive_user, status="disabled"),
            Recipient(user_id=mentioned_user, status="active"),
            Recipient(user_id=actor_id, status="active"),
            Watcher(issue_id=issue_id, user_id=active_user),
            Watcher(issue_id=issue_id, user_id=inactive_user),
            Watcher(issue_id=issue_id, user_id=actor_id),
        ]
    )
    db_session.flush()

    recipients = select_notification_recipients(
        session=db_session,
        issue_id=issue_id,
        actor_id=actor_id,
        mentioned_user_ids={mentioned_user, inactive_user},
    )

    assert set(recipients) == {
        active_user,
        mentioned_user,
    }

    assert actor_id not in recipients
    assert inactive_user not in recipients


def test_real_worker_persists_notifications_without_duplicates(
    test_engine,
    monkeypatch,
):
    issue_id = uuid4()
    watcher_id = uuid4()
    mentioned_id = uuid4()
    inactive_id = uuid4()
    actor_id = uuid4()
    comment_id = uuid4()

    status_event = build_event(
        type="issue.updated",
        payload={
            "issue_id": str(issue_id),
            "key": "TEST-44",
            "actor_id": str(actor_id),
            "changes": [
                {
                    "field": "status",
                    "from": "todo",
                    "to": "in_progress",
                }
            ],
        },
    )

    comment_event = build_event(
        type="comment.added",
        payload={
            "issue_id": str(issue_id),
            "key": "TEST-44",
            "comment_id": str(comment_id),
            "author_id": str(actor_id),
            "mentioned_user_ids": [
                str(mentioned_id),
                str(watcher_id),
            ],
        },
    )

    monkeypatch.setattr(worker, "engine", test_engine)

    channel = MagicMock()
    method = SimpleNamespace(delivery_tag=123)

    def deliver(event):
        channel.reset_mock()

        worker.process_message(
            channel,
            method,
            None,
            event.model_dump_json().encode(),
        )

        channel.basic_ack.assert_called_once_with(delivery_tag=123)
        channel.basic_nack.assert_not_called()
        channel.basic_reject.assert_not_called()

    try:
        with Session(test_engine) as session:
            session.add_all(
                [
                    Recipient(
                        user_id=watcher_id,
                        status="active",
                    ),
                    Recipient(
                        user_id=mentioned_id,
                        status="active",
                    ),
                    Recipient(
                        user_id=inactive_id,
                        status="disabled",
                    ),
                    Recipient(
                        user_id=actor_id,
                        status="active",
                    ),
                    Watcher(
                        issue_id=issue_id,
                        user_id=watcher_id,
                    ),
                    Watcher(
                        issue_id=issue_id,
                        user_id=inactive_id,
                    ),
                    Watcher(
                        issue_id=issue_id,
                        user_id=actor_id,
                    ),
                ]
            )
            session.commit()

        # Process each event twice to simulate RabbitMQ redelivery.
        deliver(status_event)
        deliver(status_event)
        deliver(comment_event)
        deliver(comment_event)

        with Session(test_engine) as session:
            notifications = session.scalars(
                select(Notification).where(Notification.issue_id == issue_id)
            ).all()

            processed = session.scalars(
                select(ProcessedEvent).where(
                    ProcessedEvent.event_id.in_(
                        [
                            status_event.event_id,
                            comment_event.event_id,
                        ]
                    )
                )
            ).all()

        assert len(processed) == 2
        assert len(notifications) == 3

        result = {(n.recipient_id, n.type) for n in notifications}

        assert result == {
            (watcher_id, "status_changed"),
            (watcher_id, "mention"),
            (mentioned_id, "mention"),
        }

        assert all(n.recipient_id not in {actor_id, inactive_id} for n in notifications)

        assert all(n.issue_key == "TEST-44" for n in notifications)

    finally:
        with Session(test_engine) as cleanup:
            cleanup.execute(
                delete(Notification).where(Notification.issue_id == issue_id)
            )
            cleanup.execute(
                delete(ProcessedEvent).where(
                    ProcessedEvent.event_id.in_(
                        [
                            status_event.event_id,
                            comment_event.event_id,
                        ]
                    )
                )
            )
            cleanup.execute(delete(Watcher).where(Watcher.issue_id == issue_id))
            cleanup.execute(
                delete(Recipient).where(
                    Recipient.user_id.in_(
                        [
                            watcher_id,
                            mentioned_id,
                            inactive_id,
                            actor_id,
                        ]
                    )
                )
            )
            cleanup.commit()


def test_activity_comment_publish_and_broker_redelivery(test_engine, monkeypatch):
    broker_url = os.getenv("TEST_COMMENT_RABBITMQ_URL")
    if not broker_url:
        pytest.skip("TEST_COMMENT_RABBITMQ_URL is not configured")
    parameters = pika.URLParameters(broker_url)
    if parameters.host != "127.0.0.1" or parameters.port <= 10000:
        pytest.fail("Use an isolated RabbitMQ broker on a random loopback port")

    issue_id, comment_id, author_id, watcher_id = (uuid4() for _ in range(4))
    event_id = None
    try:
        with Session(test_engine) as setup, setup.begin():
            setup.add(Recipient(user_id=watcher_id, status="active"))
            setup.add(Watcher(issue_id=issue_id, user_id=watcher_id))

        monkeypatch.setattr(worker, "engine", test_engine)
        activity_service = Path(__file__).resolve().parents[2] / "activity-service"
        with pika.BlockingConnection(parameters) as connection:
            channel = connection.channel()
            channel.exchange_declare(exchange="tracker.events", exchange_type="topic", durable=True)
            queue = channel.queue_declare("", exclusive=True).method.queue
            channel.queue_bind(queue, "tracker.events", routing_key="comment.added")

            subprocess.run(
                [
                    sys.executable, "-c",
                    (
                        "from types import SimpleNamespace\n"
                        "from sys import argv\n"
                        "from app.services.comment_service import publish_comment_added\n"
                        "issue, comment, author = argv[1:]\n"
                        "publish_comment_added(SimpleNamespace(issue_id=issue, id=comment, "
                        "actor_id=author, body='Test comment'), 'TEST-87')"
                    ),
                    str(issue_id), str(comment_id), str(author_id),
                ],
                cwd=activity_service,
                env={**os.environ, "RABBITMQ_URL": broker_url},
                check=True,
                timeout=15,
            )
            method, properties, body = channel.basic_get(queue)
            assert method is not None
            envelope = EventEnvelope.model_validate_json(body)
            event_id = envelope.event_id
            assert properties.message_id == str(envelope.event_id)

            # Process and commit, then drop the channel before the broker gets the ACK.
            unconfirmed = MagicMock()
            worker.process_message(unconfirmed, method, properties, body)
            unconfirmed.basic_ack.assert_called_once_with(delivery_tag=method.delivery_tag)
            channel.close()

            channel = connection.channel()
            method, properties, body = channel.basic_get(queue)
            assert method is not None and method.redelivered
            worker.process_message(channel, method, properties, body)
            assert channel.basic_get(queue)[0] is None

        with Session(test_engine) as session:
            notification = session.scalars(select(Notification).filter_by(issue_id=issue_id)).one()
            assert notification.recipient_id == watcher_id
            assert notification.actor_id == author_id
            assert notification.issue_key == "TEST-87"
            assert notification.data["comment_id"] == str(comment_id)
            assert session.get(ProcessedEvent, envelope.event_id) is not None
    finally:
        with Session(test_engine) as cleanup, cleanup.begin():
            cleanup.execute(delete(Notification).where(Notification.issue_id == issue_id))
            if event_id is not None:
                cleanup.execute(delete(ProcessedEvent).where(ProcessedEvent.event_id == event_id))
            cleanup.execute(delete(Watcher).where(Watcher.issue_id == issue_id))
            cleanup.execute(delete(Recipient).where(Recipient.user_id == watcher_id))


def test_private_notifications_filtered_before_limit_and_count(db_session, monkeypatch):
    from app.services import notification_service

    recipient_id = uuid4()
    visible_issue, hidden_issue = uuid4(), uuid4()
    for issue_id in (visible_issue, hidden_issue):
        db_session.add(
            Notification(
                recipient_id=recipient_id,
                issue_id=issue_id,
                issue_key="PRIVATE-1",
                actor_id=uuid4(),
                type="comment",
            )
        )
    db_session.flush()

    allowed = {visible_issue}
    monkeypatch.setattr(
        notification_service,
        "accessible_issues",
        lambda issue_ids, _: set(issue_ids) & allowed,
    )
    args = {"user_id": recipient_id, "authorization": "Bearer test-token"}
    listed = notification_service.list_user_notifications(db_session, limit=1, **args)
    assert [notification.issue_id for notification in listed] == [visible_issue]
    assert notification_service.get_unread_count(db_session, **args) == 1

    allowed.clear()
    assert notification_service.list_user_notifications(db_session, **args) == []
    assert notification_service.get_unread_count(db_session, **args) == 0
    assert (
        len(
            db_session.scalars(
                select(Notification).where(Notification.recipient_id == recipient_id)
            ).all()
        )
        == 2
    )
