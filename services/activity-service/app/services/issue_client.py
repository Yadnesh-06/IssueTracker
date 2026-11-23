import os
from dataclasses import dataclass
from uuid import UUID

import httpx


class IssueNotFoundError(Exception):
    """The requested issue does not exist."""


class IssueServiceUnavailableError(Exception):
    """The Issue Service could not validate the issue."""


@dataclass(frozen=True)
class IssueContext:
    key: str
    project_member_ids: list[str]


def get_issue_context(issue_id: UUID, authorization: str) -> IssueContext:
    issue_url = os.getenv("ISSUE_INTERNAL_URL")
    if not issue_url:
        raise IssueServiceUnavailableError("Issue Service is not configured")

    try:
        response = httpx.get(
            f"{issue_url.rstrip('/')}/internal/issues/{issue_id}",
            headers={"Authorization": authorization},
            timeout=2.0,
        )
        if response.status_code == 404:
            raise IssueNotFoundError("Issue not found")
        response.raise_for_status()
        data = response.json()
        member_ids = data.get("project_member_ids", []) if isinstance(data, dict) else None
        if (
            response.status_code != 200
            or not isinstance(data, dict)
            or data.get("id") != str(issue_id)
            or not isinstance(data.get("key"), str)
            or not data["key"].strip()
            or not isinstance(member_ids, list)
            or any(not isinstance(member_id, str) for member_id in member_ids)
        ):
            raise IssueServiceUnavailableError("Invalid response from Issue Service")
        return IssueContext(key=data["key"], project_member_ids=member_ids)
    except IssueNotFoundError:
        raise
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        raise IssueServiceUnavailableError("Issue Service could not validate issue") from exc


def validate_issue(issue_id: UUID, authorization: str) -> str:
    return get_issue_context(issue_id, authorization).key
