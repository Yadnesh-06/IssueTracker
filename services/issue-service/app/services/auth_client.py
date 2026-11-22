import os
from threading import Lock
from uuid import UUID

import httpx
from cachetools import TTLCache

_assignee_cache: TTLCache[UUID, bool] = TTLCache(maxsize=1000, ttl=60)
_cache_lock = Lock()


class AuthServiceUnavailableError(Exception):
    """Raised when the Auth Service cannot validate a user."""


def validate_assignee(assignee_id: UUID) -> bool:
    """Check whether an assignee exists and is active."""
    with _cache_lock:
        cached = _assignee_cache.get(assignee_id)
    if cached is not None:
        return cached

    active = validate_active_user(assignee_id)

    with _cache_lock:
        _assignee_cache[assignee_id] = active
    return active


def validate_active_user(user_id: UUID) -> bool:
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
            active = False
        else:
            response.raise_for_status()
            data = response.json()
            if (
                response.status_code != 200
                or not isinstance(data, dict)
                or data.get("id") != str(user_id)
                or data.get("status") not in ("active", "disabled", "deleted")
            ):
                raise AuthServiceUnavailableError("Invalid response from Auth Service")
            active = data["status"] == "active"
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        raise AuthServiceUnavailableError(
            "Auth Service could not validate user"
        ) from exc
    return active
