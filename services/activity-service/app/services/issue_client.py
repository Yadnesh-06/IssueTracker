import os
from uuid import UUID

import httpx


class IssueNotFoundError(Exception):
    """Raised when the requested issue does not exist."""


class IssueServiceUnavailableError(Exception):
    """Raised when the Issue Service cannot validate an issue."""


def validate_issue(issue_id: UUID, authorization: str) -> str:
    issue_url = os.getenv("ISSUE_INTERNAL_URL")

    if not issue_url:
        raise IssueServiceUnavailableError(
            "Issue Service is not configured"
        )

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

        if (
            response.status_code != 200
            or not isinstance(data, dict)
            or data.get("id") != str(issue_id)
            or not isinstance(data.get("key"), str)
            or not data["key"].strip()
        ):
            raise IssueServiceUnavailableError(
                "Invalid response from Issue Service"
            )

        return data["key"]

    except IssueNotFoundError:
        raise
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        raise IssueServiceUnavailableError(
            "Issue Service could not validate issue"
        ) from exc
