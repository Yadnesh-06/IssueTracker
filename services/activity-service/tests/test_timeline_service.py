from app.services.timeline_service import _map_change


def test_status_change_mapping():
    assert _map_change("status", "open", "in_progress") == (
        "status_changed",
        {"from": "open", "to": "in_progress"},
    )


def test_assignee_change_mapping():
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
        {
            "field": "title",
            "from": "Old title",
            "to": "New title",
        },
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
    result = _map_change(
        "links",
        [{"key": "PROJ-1"}],
        [{"key": "PROJ-2"}],
    )

    assert result == [
        ("link_added", {"keys": ["PROJ-2"]}),
        ("link_removed", {"keys": ["PROJ-1"]}),
    ]


def test_issue_deleted_removes_entries_for_that_issue():
    from unittest.mock import Mock
    from uuid import uuid4

    from app.models import TimelineEntry
    from app.services.timeline_service import process_issue_event
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.sql.dml import Delete

    session = Mock()
    issue_id = uuid4()

    handled = process_issue_event(
        session=session,
        event_id=uuid4(),
        event_type="issue.deleted",
        occurred_at=None,
        payload={"issue_id": str(issue_id)},
    )

    assert handled is True
    session.execute.assert_called_once()

    statement = session.execute.call_args.args[0]
    assert isinstance(statement, Delete)
    assert statement.table.name == TimelineEntry.__tablename__

    compiled = statement.compile(dialect=postgresql.dialect())
    assert 'DELETE FROM timeline_entries' in str(compiled)
    assert issue_id in compiled.params.values()
