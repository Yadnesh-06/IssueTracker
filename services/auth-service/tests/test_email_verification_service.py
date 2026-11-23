from unittest.mock import MagicMock

import pytest
from app.services.email_verification_service import (
    EmailVerificationError,
    get_email_verification_status,
    is_email_verified,
    request_email_verification,
)
from botocore.exceptions import ClientError


@pytest.fixture
def ses_client(monkeypatch):
    client = MagicMock()

    monkeypatch.setattr(
        "app.services.email_verification_service.get_ses_client",
        lambda: client,
    )

    return client


def make_client_error(code, operation):
    return ClientError(
        {
            "Error": {
                "Code": code,
                "Message": "Simulated SES error",
            }
        },
        operation,
    )


def test_verified_ses_identity(ses_client):
    ses_client.get_email_identity.return_value = {
        "VerificationStatus": "SUCCESS",
    }

    assert is_email_verified("user@example.com") is True


def test_pending_ses_identity(ses_client):
    ses_client.get_email_identity.return_value = {
        "VerificationStatus": "PENDING",
    }

    assert is_email_verified("user@example.com") is False


def test_missing_ses_identity(ses_client):
    ses_client.get_email_identity.side_effect = make_client_error(
        "NotFoundException",
        "GetEmailIdentity",
    )

    assert get_email_verification_status("user@example.com") == "NOT_STARTED"


@pytest.mark.parametrize(
    "verification_status",
    ["SUCCESS", "PENDING", "FAILED", "TEMPORARY_FAILURE"],
)
def test_skip_existing_ses_identity(
    ses_client,
    verification_status,
    monkeypatch,
):
    legacy_client = MagicMock()
    monkeypatch.setattr(
        "app.services.email_verification_service.get_ses_legacy_client",
        lambda: legacy_client,
    )
    ses_client.get_email_identity.return_value = {
        "VerificationStatus": verification_status,
    }

    result = request_email_verification("user@example.com")

    assert result == ("SUCCESS" if verification_status == "SUCCESS" else "PENDING")
    ses_client.create_email_identity.assert_not_called()
    if verification_status != "SUCCESS":
        legacy_client.verify_email_identity.assert_called_once_with(
            EmailAddress="user@example.com",
        )
    else:
        legacy_client.verify_email_identity.assert_not_called()


def test_create_new_ses_identity(ses_client):
    ses_client.get_email_identity.side_effect = [
        make_client_error(
            "NotFoundException",
            "GetEmailIdentity",
        ),
        {"VerificationStatus": "PENDING"},
    ]

    result = request_email_verification("user@example.com")

    assert result == "PENDING"

    ses_client.create_email_identity.assert_called_once_with(
        EmailIdentity="user@example.com"
    )


def test_ses_status_failure(ses_client):
    ses_client.get_email_identity.side_effect = make_client_error(
        "AccessDeniedException",
        "GetEmailIdentity",
    )

    with pytest.raises(EmailVerificationError):
        get_email_verification_status("user@example.com")


def test_ses_identity_creation_failure(ses_client):
    ses_client.get_email_identity.side_effect = make_client_error(
        "NotFoundException",
        "GetEmailIdentity",
    )

    ses_client.create_email_identity.side_effect = make_client_error(
        "AccessDeniedException",
        "CreateEmailIdentity",
    )

    with pytest.raises(EmailVerificationError):
        request_email_verification("user@example.com")


def test_concurrent_ses_identity_creation(ses_client):
    ses_client.get_email_identity.side_effect = [
        make_client_error(
            "NotFoundException",
            "GetEmailIdentity",
        ),
        {"VerificationStatus": "PENDING"},
    ]

    ses_client.create_email_identity.side_effect = make_client_error(
        "AlreadyExistsException",
        "CreateEmailIdentity",
    )

    result = request_email_verification("user@example.com")

    assert result == "PENDING"
