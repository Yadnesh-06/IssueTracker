from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.services import comment_notification_handler
from common.events import build_event


@pytest.fixture
def context(monkeypatch):
    session = MagicMock()

    issue_id = uuid4()
    author_id = uuid4()
    watcher_id = uuid4()
    mentioned_id = uuid4()

    def select_recipients(
        session,
        issue_id,
        actor_id,
        mentioned_user_ids=None,
        include_watchers=True,
        additional_user_ids=None,
    ):
        recipients = set()

        if include_watchers:
            recipients.add(watcher_id)

        recipients.update(mentioned_user_ids or set())
        recipients.update(additional_user_ids or set())
        recipients.discard(actor_id)

        return sorted(recipients)

    monkeypatch.setattr(
        comment_notification_handler,
        "select_notification_recipients",
        select_recipients,
    )

    return {
        "session": session,
        "issue_id": issue_id,
        "author_id": author_id,
        "watcher_id": watcher_id,
        "mentioned_id": mentioned_id,
    }


def make_comment_event(context, mentioned_user_ids=None, project_member_ids=None):
    if mentioned_user_ids is None:
        mentioned_user_ids = []
    if project_member_ids is None:
        project_member_ids = []

    return build_event(
        type="comment.added",
        payload={
            "issue_id": str(context["issue_id"]),
            "key": "TEST-1",
            "comment_id": str(uuid4()),
            "author_id": str(context["author_id"]),
            "mentioned_user_ids": [
                str(user_id) for user_id in mentioned_user_ids
            ],
            "project_member_ids": [str(user_id) for user_id in project_member_ids],
        },
    )


def get_notifications(context):
    return [
        call.args[0]
        for call in context["session"].add.call_args_list
    ]


def test_comment_notifies_watcher(context):
    event = make_comment_event(context)

    comment_notification_handler.handle_comment_notification_event(
        context["session"],
        event,
    )

    notifications = get_notifications(context)

    assert len(notifications) == 1
    assert notifications[0].recipient_id == context["watcher_id"]
    assert notifications[0].type == "comment"


def test_comment_notifies_project_members(context):
    event = make_comment_event(context, project_member_ids=[context["mentioned_id"]])
    comment_notification_handler.handle_comment_notification_event(context["session"], event)
    types_by_recipient = {notification.recipient_id: notification.type for notification in get_notifications(context)}
    assert types_by_recipient[context["mentioned_id"]] == "comment"
    assert types_by_recipient[context["watcher_id"]] == "comment"


def test_mentioned_user_receives_mention(context):
    event = make_comment_event(
        context,
        [context["mentioned_id"]],
    )

    comment_notification_handler.handle_comment_notification_event(
        context["session"],
        event,
    )

    notifications = get_notifications(context)

    notification_types = {
        n.recipient_id: n.type for n in notifications
    }

    assert notification_types == {
        context["watcher_id"]: "comment",
        context["mentioned_id"]: "mention",
    }


def test_mention_takes_priority_over_comment(context):
    event = make_comment_event(
        context,
        [context["watcher_id"]],
    )

    comment_notification_handler.handle_comment_notification_event(
        context["session"],
        event,
    )

    notifications = get_notifications(context)

    assert len(notifications) == 1
    assert notifications[0].recipient_id == context["watcher_id"]
    assert notifications[0].type == "mention"


def test_author_is_excluded(context):
    event = make_comment_event(
        context,
        [context["author_id"]],
    )

    comment_notification_handler.handle_comment_notification_event(
        context["session"],
        event,
    )

    notifications = get_notifications(context)

    assert all(
        n.recipient_id != context["author_id"]
        for n in notifications
    )


def test_duplicate_mentions_create_one_notification(context):
    mentioned_id = context["mentioned_id"]

    event = make_comment_event(
        context,
        [mentioned_id, mentioned_id, mentioned_id],
    )

    comment_notification_handler.handle_comment_notification_event(
        context["session"],
        event,
    )

    notifications = get_notifications(context)

    recipient_ids = [
        n.recipient_id for n in notifications
    ]

    assert len(recipient_ids) == len(set(recipient_ids))
    assert len(notifications) == 2


def test_invalid_event_type_is_rejected(context):
    event = build_event(
        type="issue.updated",
        payload={},
    )

    with pytest.raises(ValueError):
        comment_notification_handler.handle_comment_notification_event(
            context["session"],
            event,
        )

    context["session"].add.assert_not_called()


def test_handler_does_not_commit(context):
    event = make_comment_event(context)

    comment_notification_handler.handle_comment_notification_event(
        context["session"],
        event,
    )

    context["session"].commit.assert_not_called()
