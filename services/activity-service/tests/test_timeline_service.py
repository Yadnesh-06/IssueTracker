from unittest.mock import MagicMock
from uuid import uuid4

from app.services.timeline_service import process_issue_event
from sqlalchemy.dialects import postgresql


def make_payload(**overrides):
    payload = {
        "issue_id": str(uuid4()),
        "project_id": str(uuid4()),
        "key": "TEST-1",
        "actor_id": str(uuid4()),
        "type": "task",
        "title": "Test issue",
        "changes": [],
    }
    payload.update(overrides)
    return payload


def make_statement(session, index=0):
    statement = session.execute.call_args_list[index].args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    return statement, compiled


def test_issue_updated_creates_idempotent_timeline_entry():
    session = MagicMock()
    event_id = uuid4()
    payload = make_payload(
        changes=[
            {
                "field": "priority",
                "from": "medium",
                "to": "high",
            }
        ]
    )

    result = process_issue_event(
        session, event_id, "issue.updated", None, payload
    )

    assert result is True
    session.execute.assert_called_once()

    _, compiled = make_statement(session)

    assert "ON CONFLICT DO NOTHING" in str(compiled)
    assert compiled.params["type"] == "priority_changed"
    assert compiled.params["event_id"] == f"{event_id}:0"
    assert compiled.params["data"] == {
        "from": "medium",
        "to": "high",
    }


def test_assignee_change_maps_to_assigned_entry():
    session = MagicMock()
    payload = make_payload(
        changes=[
            {
                "field": "assignee_id",
                "from": None,
                "to": str(uuid4()),
            }
        ]
    )

    process_issue_event(session, uuid4(), "issue.updated", None, payload)

    _, compiled = make_statement(session)
    assert compiled.params["type"] == "assigned"


def test_link_changes_create_added_and_removed_entries():
    session = MagicMock()
    payload = make_payload(
        changes=[
            {
                "field": "links",
                "from": [{"key": "TEST-2"}, {"key": "TEST-3"}],
                "to": [{"key": "TEST-3"}, {"key": "TEST-4"}],
            }
        ]
    )

    process_issue_event(session, uuid4(), "issue.updated", None, payload)

    assert session.execute.call_count == 2

    _, added = make_statement(session, 0)
    _, removed = make_statement(session, 1)

    assert added.params["type"] == "link_added"
    assert added.params["data"] == {"keys": ["TEST-4"]}
    assert removed.params["type"] == "link_removed"
    assert removed.params["data"] == {"keys": ["TEST-2"]}
    assert added.params["event_id"] != removed.params["event_id"]
    assert added.params["event_id"].endswith(":0:0")
    assert removed.params["event_id"].endswith(":0:1")


def test_issue_created_inserts_created_entry():
    session = MagicMock()
    event_id = uuid4()
    payload = make_payload()

    result = process_issue_event(
        session, event_id, "issue.created", None, payload
    )

    assert result is True
    session.execute.assert_called_once()

    _, compiled = make_statement(session)
    assert compiled.params["type"] == "created"
    assert compiled.params["event_id"] == f"{event_id}:0"


def test_issue_deleted_removes_issue_timeline_entries():
    session = MagicMock()
    issue_id = uuid4()

    result = process_issue_event(
        session,
        uuid4(),
        "issue.deleted",
        None,
        {"issue_id": str(issue_id)},
    )

    assert result is True
    session.execute.assert_called_once()

    statement = session.execute.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())

    assert "DELETE FROM timeline_entries" in str(compiled)
    assert compiled.params["issue_id_1"] == issue_id


def test_unsupported_event_returns_false_without_database_operation():
    session = MagicMock()

    result = process_issue_event(
        session, uuid4(), "issue.unknown", None, {}
    )

    assert result is False
    session.execute.assert_not_called()


from app.services.timeline_service import _map_change


def test_status_change_mapping():
    assert _map_change("status", "open", "in_progress") == (
        "status_changed",
        {"from": "open", "to": "in_progress"},
    )


def test_assignee_mapping():
    assert _map_change("assignee_id", None, "user-123") == (
        "assigned",
        {"from": None, "to": "user-123"},
    )


def test_unassignment_mapping():
    assert _map_change("assignee_id", "user-123", None) == (
        "unassigned",
        {"from": "user-123", "to": None},
    )


def test_description_change_does_not_expose_description():
    assert _map_change("description", None, None) == (
        "field_changed",
        {"field": "description"},
    )


def test_title_change_mapping():
    assert _map_change("title", "Old title", "New title") == (
        "field_changed",
        {"field": "title", "from": "Old title", "to": "New title"},
    )


def test_labels_change_mapping():
    assert _map_change("labels", ["bug"], ["bug", "urgent"]) == (
        "labels_changed",
        {"from": ["bug"], "to": ["bug", "urgent"]},
    )


def test_issue_date_change_mapping():
    assert _map_change("start_date", None, "2026-03-01") == (
        "start_date_changed",
        {"from": None, "to": "2026-03-01"},
    )
    assert _map_change("due_date", "2026-03-01", "2026-03-14") == (
        "due_date_changed",
        {"from": "2026-03-01", "to": "2026-03-14"},
    )
    assert _map_change("due_date", "2026-03-14", None) == (
        "due_date_changed",
        {"from": "2026-03-14", "to": None},
    )


def test_unknown_field_is_ignored():
    assert _map_change("unknown_field", "old", "new") is None


def test_link_change_mapping():
    assert _map_change(
        "links",
        [{"key": "PROJ-1"}],
        [{"key": "PROJ-2"}],
    ) == [
        ("link_added", {"keys": ["PROJ-2"]}),
        ("link_removed", {"keys": ["PROJ-1"]}),
    ]
