import os
from typing import Literal
from uuid import UUID

import httpx


class AuthServiceUnavailableError(Exception):
    """Raised when the Auth Service cannot validate a user."""


def validate_active_user(user_id: UUID) -> bool:
    return get_user_status(user_id) == "active"


def get_user_status(user_id: UUID) -> Literal["active", "disabled", "deleted"] | None:
    auth_url = os.getenv("AUTH_INTERNAL_URL")
    token = os.getenv("INTERNAL_SERVICE_TOKEN")
    if not auth_url or not token:
        raise AuthServiceUnavailableError("Auth Service is not configured")

    try:
        response = httpx.get(
            f"{auth_url.rstrip('/')}/internal/users/{user_id}",
            headers={"X-Service-Token": token},
            timeout=2.0,
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        data = response.json()
        if (
            response.status_code != 200
            or not isinstance(data, dict)
            or data.get("id") != str(user_id)
            or data.get("status") not in ("active", "disabled", "deleted")
        ):
            raise AuthServiceUnavailableError("Invalid response from Auth Service")
        return data["status"]
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        raise AuthServiceUnavailableError(
            "Auth Service could not validate user"
        ) from exc
