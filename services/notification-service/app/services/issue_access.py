import os
from typing import Annotated
from uuid import UUID

import httpx
from common.auth import CurrentUser, get_current_user
from fastapi import Depends, Header, HTTPException


def accessible_issues(issue_ids: list[UUID], authorization: str) -> set[UUID]:
    issue_url = os.getenv("ISSUE_INTERNAL_URL", "http://issue-api:8000").rstrip("/")
    accessible: set[UUID] = set()
    try:
        if issue_ids:
            with httpx.Client(timeout=2.0) as client:
                for start in range(0, len(issue_ids), 100):
                    batch = issue_ids[start : start + 100]
                    response = client.post(
                        f"{issue_url}/internal/issues/accessible",
                        json=[str(issue_id) for issue_id in batch],
                        headers={"Authorization": authorization},
                    )
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, list):
                        raise TypeError("Expected a list of issue IDs")
                    allowed = {
                        UUID(value) for value in payload if isinstance(value, str)
                    }
                    if len(allowed) != len(payload) or not allowed.issubset(batch):
                        raise ValueError("Unexpected issue IDs")
                    accessible.update(allowed)
    except (httpx.HTTPError, httpx.InvalidURL, TypeError, ValueError) as exc:
        raise HTTPException(
            503,
            detail={
                "code": "ISSUE_SERVICE_UNAVAILABLE",
                "message": "Unable to validate issue access",
            },
        ) from exc
    return accessible


def require_watcher_access(
    issue_id: UUID,
    _current_user: Annotated[CurrentUser, Depends(get_current_user)],
    authorization: Annotated[str, Header()],
) -> None:
    if issue_id not in accessible_issues([issue_id], authorization):
        raise HTTPException(
            404, detail={"code": "ISSUE_NOT_FOUND", "message": "Issue not found"}
        )
