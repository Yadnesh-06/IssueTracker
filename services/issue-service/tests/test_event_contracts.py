import json
from pathlib import Path
from uuid import uuid4

from app.models import OutboxEvent, Project
from app.schemas.issue import IssueCreate, IssuePatch
from app.services.issue_service import create_issue, delete_issue, update_issue
from jsonschema import Draft202012Validator, FormatChecker

CONTRACTS_DIR = (
    Path(__file__).resolve().parents[3]
    / "contracts"
    / "events"
)


def test_issue_events_match_json_contracts(db_session):
    suffix = "".join(
        chr(ord("A") + int(char, 16))
        for char in uuid4().hex[:6]
    )
    project = Project(
        key=f"P{suffix}",
        name="Event contract test project",
        issue_counter=0,
    )
    db_session.add(project)
    db_session.flush()
    actor_id = uuid4()

    issue = create_issue(
        db=db_session,
        data=IssueCreate(
            project_id=project.id,
            type="task",
            title="Event contract issue",
            description="Details",
            priority="low",
        ),
        reporter_id=actor_id,
        request_id="contract-create-request",
    )
    update_issue(
        db=db_session,
        issue_id=issue.id,
        data=IssuePatch(title="Updated contract issue"),
        actor_id=actor_id,
        request_id="contract-update-request",
    )
    delete_issue(
        db=db_session,
        issue_id=issue.id,
        actor_id=actor_id,
        request_id="contract-delete-request",
    )

    events = {
        event.type: event
        for event in db_session.query(OutboxEvent).all()
    }
    for event_type in ("issue.created", "issue.updated", "issue.deleted"):
        schema_path = CONTRACTS_DIR / f"{event_type}.v1.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        validator = Draft202012Validator(
            schema,
            format_checker=FormatChecker(),
        )
        validator.validate(events[event_type].payload)
