from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.services import issue_notification_handler
from common.events import build_event


@pytest.fixture
def notification_context(monkeypatch):
    session = MagicMock()

    issue_id = uuid4()
    actor_id = uuid4()
    watcher_id = uuid4()
    assignee_id = uuid4()

    def select_recipients(
        session,
        issue_id,
        actor_id,
        mentioned_user_ids=None,
        include_watchers=True,
    ):
        recipients = set()

        if include_watchers:
            recipients.add(watcher_id)

        recipients.update(mentioned_user_ids or set())
        recipients.discard(actor_id)

        return sorted(recipients)

    monkeypatch.setattr(
        issue_notification_handler,
        "select_notification_recipients",
        select_recipients,
    )

    return {
        "session": session,
        "issue_id": issue_id,
        "actor_id": actor_id,
        "watcher_id": watcher_id,
        "assignee_id": assignee_id,
    }


def make_event(context, changes):
    return build_event(
        type="issue.updated",
        payload={
            "issue_id": str(context["issue_id"]),
            "key": "TEST-1",
            "actor_id": str(context["actor_id"]),
            "changes": changes,
        },
    )


def get_notifications(context):
    return [
        call.args[0]
        for call in context["session"].add.call_args_list
    ]


def test_assignment_change_notifies_watcher_and_assignee(
    notification_context,
):
    context = notification_context

    event = make_event(
        context,
        [
            {
                "field": "assignee_id",
                "from": None,
                "to": str(context["assignee_id"]),
            }
        ],
    )

    issue_notification_handler.handle_issue_notification_event(
        context["session"],
        event,
    )

    notifications = get_notifications(context)

    assert len(notifications) == 2

    assert {n.recipient_id for n in notifications} == {
        context["watcher_id"],
        context["assignee_id"],
    }

    assert all(n.type == "assigned" for n in notifications)


def test_status_change_notifies_watchers(notification_context):
    context = notification_context

    event = make_event(
        context,
        [
            {
                "field": "status",
                "from": "todo",
                "to": "in_progress",
            }
        ],
    )

    issue_notification_handler.handle_issue_notification_event(
        context["session"],
        event,
    )

    notifications = get_notifications(context)

    assert len(notifications) == 1
    assert notifications[0].recipient_id == context["watcher_id"]
    assert notifications[0].type == "status_changed"

    assert notifications[0].data == {
        "from": "todo",
        "to": "in_progress",
    }


def test_actor_is_not_notified(notification_context):
    context = notification_context

    # The actor is also the newly assigned user.
    event = make_event(
        context,
        [
            {
                "field": "assignee_id",
                "from": None,
                "to": str(context["actor_id"]),
            }
        ],
    )

    issue_notification_handler.handle_issue_notification_event(
        context["session"],
        event,
    )

    notifications = get_notifications(context)

    assert all(
        n.recipient_id != context["actor_id"]
        for n in notifications
    )


def test_unchanged_status_creates_no_notifications(
    notification_context,
):
    context = notification_context

    event = make_event(
        context,
        [
            {
                "field": "status",
                "from": "todo",
                "to": "todo",
            }
        ],
    )

    issue_notification_handler.handle_issue_notification_event(
        context["session"],
        event,
    )

    context["session"].add.assert_not_called()


def test_assignment_and_status_do_not_duplicate_recipient(
    notification_context,
):
    context = notification_context

    event = make_event(
        context,
        [
            {
                "field": "status",
                "from": "todo",
                "to": "in_progress",
            },
            {
                "field": "assignee_id",
                "from": None,
                "to": str(context["assignee_id"]),
            },
        ],
    )

    issue_notification_handler.handle_issue_notification_event(
        context["session"],
        event,
    )

    notifications = get_notifications(context)

    recipient_ids = [n.recipient_id for n in notifications]

    assert len(recipient_ids) == len(set(recipient_ids))
    assert len(notifications) == 2

    # Assignment takes priority for recipients of both changes.
    assert all(n.type == "assigned" for n in notifications)


def test_invalid_event_type_is_rejected(notification_context):
    context = notification_context

    event = build_event(
        type="issue.created",
        payload={},
    )

    with pytest.raises(ValueError):
        issue_notification_handler.handle_issue_notification_event(
            context["session"],
            event,
        )

    context["session"].add.assert_not_called()


def test_handler_does_not_commit_transaction(notification_context):
    context = notification_context

    event = make_event(
        context,
        [
            {
                "field": "status",
                "from": "todo",
                "to": "done",
            }
        ],
    )

    issue_notification_handler.handle_issue_notification_event(
        context["session"],
        event,
    )

    context["session"].commit.assert_not_called()