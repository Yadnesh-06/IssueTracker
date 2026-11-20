import os
from uuid import UUID

import httpx


class AuthServiceUnavailableError(Exception):
    """Raised when the Auth Service cannot validate a user."""


def validate_assignee(
    assignee_id: UUID | None,
    access_token: str,
) -> bool:
    """Check whether an assignee exists and is active."""

    if assignee_id is None:
        return True

    auth_url = os.getenv("AUTH_INTERNAL_URL")

    if not auth_url:
        raise AuthServiceUnavailableError(
            "Auth Service URL is not configured"
        )

    try:
        response = httpx.post(
            f"{auth_url.rstrip('/')}/api/users/batch",
            json={"user_ids": [str(assignee_id)]},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=5.0,
        )
        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict) or not isinstance(
            data.get("users"), list
        ):
            raise AuthServiceUnavailableError(
                "Invalid response from Auth Service"
            )

        for user in data["users"]:
            if not isinstance(user, dict):
                raise AuthServiceUnavailableError(
                    "Invalid user data from Auth Service"
                )

            if user.get("id") == str(assignee_id):
                return isinstance(user.get("username"), str) and bool(
                    user["username"].strip()
                )

        return False

    except httpx.HTTPError as exc:
        raise AuthServiceUnavailableError(
            "Auth Service is unavailable"
        ) from exc