import smtplib
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from app.services.email_service import (
    EmailDeliveryError,
    send_password_reset_email,
)


@pytest.fixture
def smtp_settings(monkeypatch):
    settings = SimpleNamespace(
        SMTP_HOST="email-smtp.ap-southeast-2.amazonaws.com",
        SMTP_PORT=587,
        SMTP_USERNAME="test-smtp-user",
        SMTP_PASSWORD="test-smtp-password",
        SMTP_FROM_EMAIL="sender@example.com",
        SMTP_USE_STARTTLS=True,
        SMTP_TIMEOUT_SECONDS=10,
        PASSWORD_RESET_TOKEN_EXPIRE_MINUTES=30,
    )

    monkeypatch.setattr(
        "app.services.email_service.get_settings",
        lambda: settings,
    )

    return settings


@pytest.fixture
def smtp_connection(monkeypatch):
    connection = MagicMock()
    smtp = connection.__enter__.return_value
    smtp.send_message.return_value = {}

    factory = MagicMock(return_value=connection)

    monkeypatch.setattr(
        "app.services.email_service.smtplib.SMTP",
        factory,
    )

    return factory, smtp, connection


def test_send_password_reset_email_uses_smtp(
    smtp_settings,
    smtp_connection,
):
    factory, smtp, _ = smtp_connection

    reset_url = "http://localhost:5173/reset-password?token=test-token"

    send_password_reset_email(
        "recipient@example.com",
        reset_url,
    )

    factory.assert_called_once_with(
        host=smtp_settings.SMTP_HOST,
        port=smtp_settings.SMTP_PORT,
        timeout=smtp_settings.SMTP_TIMEOUT_SECONDS,
    )

    smtp.starttls.assert_called_once()

    smtp.login.assert_called_once_with(
        smtp_settings.SMTP_USERNAME,
        smtp_settings.SMTP_PASSWORD,
    )

    smtp.send_message.assert_called_once()

    message = smtp.send_message.call_args.args[0]

    assert message["From"] == smtp_settings.SMTP_FROM_EMAIL
    assert message["To"] == "recipient@example.com"
    assert reset_url in message.get_content()
    assert "30 minutes" in message.get_content()


def test_smtp_missing_configuration(smtp_settings):
    smtp_settings.SMTP_USERNAME = None

    with pytest.raises(EmailDeliveryError):
        send_password_reset_email(
            "recipient@example.com",
            "https://example.com/reset-password",
        )


def test_smtp_authentication_failure(
    smtp_settings,
    smtp_connection,
):
    _, smtp, _ = smtp_connection

    smtp.login.side_effect = smtplib.SMTPAuthenticationError(
        535,
        b"Authentication failed",
    )

    with pytest.raises(EmailDeliveryError):
        send_password_reset_email(
            "recipient@example.com",
            "https://example.com/reset-password",
        )

    smtp.send_message.assert_not_called()


def test_smtp_connection_timeout(
    smtp_settings,
    smtp_connection,
):
    factory, _, _ = smtp_connection

    factory.side_effect = TimeoutError("SMTP timeout")

    with pytest.raises(EmailDeliveryError):
        send_password_reset_email(
            "recipient@example.com",
            "https://example.com/reset-password",
        )


def test_smtp_delivery_failure(
    smtp_settings,
    smtp_connection,
):
    _, smtp, _ = smtp_connection

    smtp.send_message.side_effect = smtplib.SMTPDataError(
        554,
        b"Message rejected",
    )

    with pytest.raises(EmailDeliveryError):
        send_password_reset_email(
            "recipient@example.com",
            "https://example.com/reset-password",
        )


def test_smtp_recipient_refused(
    smtp_settings,
    smtp_connection,
):
    _, smtp, _ = smtp_connection

    smtp.send_message.return_value = {
        "recipient@example.com": (554, b"Recipient rejected")
    }

    with pytest.raises(EmailDeliveryError):
        send_password_reset_email(
            "recipient@example.com",
            "https://example.com/reset-password",
        )


def test_smtp_close_failure_after_acceptance(
    smtp_settings,
    smtp_connection,
):
    _, smtp, connection = smtp_connection

    connection.__exit__.side_effect = smtplib.SMTPServerDisconnected(
        "Connection closed"
    )

    send_password_reset_email(
        "recipient@example.com",
        "https://example.com/reset-password",
    )

    smtp.send_message.assert_called_once()


def test_smtp_implicit_tls(
    smtp_settings,
    monkeypatch,
):
    smtp_settings.SMTP_USE_STARTTLS = False
    smtp_settings.SMTP_PORT = 465

    connection = MagicMock()
    smtp = connection.__enter__.return_value
    smtp.send_message.return_value = {}

    factory = MagicMock(return_value=connection)

    monkeypatch.setattr(
        "app.services.email_service.smtplib.SMTP_SSL",
        factory,
    )

    send_password_reset_email(
        "recipient@example.com",
        "https://example.com/reset-password",
    )

    factory.assert_called_once()
    smtp.starttls.assert_not_called()
    smtp.login.assert_called_once()
    smtp.send_message.assert_called_once()
