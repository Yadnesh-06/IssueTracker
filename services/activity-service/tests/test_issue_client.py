from unittest.mock import Mock
from uuid import UUID

import httpx
import pytest
from app.services.issue_client import (
    IssueNotFoundError,
    IssueServiceUnavailableError,
    get_issue_context,
    validate_issue,
)

ISSUE_ID = UUID("12345678-1234-5678-1234-567812345678")
ISSUE_URL = "http://issue-service:8000"


def test_validate_issue_success(monkeypatch):
    monkeypatch.setenv("ISSUE_INTERNAL_URL", ISSUE_URL)
    response = Mock()
    response.status_code = 200
    response.json.return_value = {"id": str(ISSUE_ID), "key": "TEST-1"}

    get = Mock(return_value=response)
    monkeypatch.setattr(httpx, "get", get)

    assert validate_issue(ISSUE_ID, "Bearer test-token") == "TEST-1"

    get.assert_called_once_with(
        f"{ISSUE_URL}/internal/issues/{ISSUE_ID}",
        headers={"Authorization": "Bearer test-token"},
        timeout=2.0,
    )


def test_get_issue_context_returns_project_members(monkeypatch):
    monkeypatch.setenv("ISSUE_INTERNAL_URL", ISSUE_URL)
    response = Mock(status_code=200)
    response.json.return_value = {
        "id": str(ISSUE_ID),
        "key": "TEST-1",
        "project_member_ids": [str(ISSUE_ID)],
    }
    monkeypatch.setattr(httpx, "get", Mock(return_value=response))

    context = get_issue_context(ISSUE_ID, "Bearer test-token")

    assert context.key == "TEST-1"
    assert context.project_member_ids == [str(ISSUE_ID)]


def test_validate_issue_not_found(monkeypatch):
    monkeypatch.setenv("ISSUE_INTERNAL_URL", ISSUE_URL)
    response = Mock()
    response.status_code = 404

    monkeypatch.setattr(httpx, "get", Mock(return_value=response))

    with pytest.raises(IssueNotFoundError):
        validate_issue(ISSUE_ID, "Bearer test-token")


@pytest.mark.parametrize("status_code", [401, 403, 500, 503])
def test_validate_issue_http_failure(monkeypatch, status_code):
    monkeypatch.setenv("ISSUE_INTERNAL_URL", ISSUE_URL)
    response = Mock()
    response.status_code = status_code
    response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "Request failed",
        request=Mock(),
        response=Mock(),
    )

    monkeypatch.setattr(httpx, "get", Mock(return_value=response))

    with pytest.raises(IssueServiceUnavailableError):
        validate_issue(ISSUE_ID, "Bearer test-token")


def test_validate_issue_timeout(monkeypatch):
    monkeypatch.setenv("ISSUE_INTERNAL_URL", ISSUE_URL)
    monkeypatch.setattr(
        httpx,
        "get",
        Mock(side_effect=httpx.TimeoutException("Timed out")),
    )

    with pytest.raises(IssueServiceUnavailableError):
        validate_issue(ISSUE_ID, "Bearer test-token")


@pytest.mark.parametrize(
    "response_body",
    [
        {"id": str(UUID("87654321-4321-8765-4321-876543218765"))},
        {"id": str(ISSUE_ID)},
        {"id": str(ISSUE_ID), "key": " "},
        {},
        [],
    ],
)
def test_validate_issue_invalid_response(monkeypatch, response_body):
    monkeypatch.setenv("ISSUE_INTERNAL_URL", ISSUE_URL)
    response = Mock()
    response.status_code = 200
    response.json.return_value = response_body

    monkeypatch.setattr(httpx, "get", Mock(return_value=response))

    with pytest.raises(IssueServiceUnavailableError):
        validate_issue(ISSUE_ID, "Bearer test-token")


def test_validate_issue_invalid_json(monkeypatch):
    monkeypatch.setenv("ISSUE_INTERNAL_URL", ISSUE_URL)
    response = Mock()
    response.status_code = 200
    response.json.side_effect = ValueError("Invalid JSON")

    monkeypatch.setattr(httpx, "get", Mock(return_value=response))

    with pytest.raises(IssueServiceUnavailableError):
        validate_issue(ISSUE_ID, "Bearer test-token")


def test_validate_issue_missing_configuration(monkeypatch):
    monkeypatch.delenv("ISSUE_INTERNAL_URL", raising=False)

    with pytest.raises(IssueServiceUnavailableError):
        validate_issue(ISSUE_ID, "Bearer test-token")
