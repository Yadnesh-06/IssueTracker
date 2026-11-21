import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from app.core.security import verify_password
from app.models.password_reset import PasswordResetToken
from app.models.user import User
from app.services.email_service import EmailDeliveryError
from app.services.email_verification_service import EmailVerificationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

GENERIC_RESET_RESPONSE = {
    "message": (
        "If an eligible account exists for that email address, "
        "password reset instructions will be sent."
    )
}


@pytest.fixture(autouse=True)
def mock_ses_verification(monkeypatch):
    """Prevent automated password-reset tests from calling AWS."""

    monkeypatch.setattr(
        "app.api.auth.request_email_verification",
        lambda email: "PENDING",
    )

    monkeypatch.setattr(
        "app.services.password_reset_service.is_email_verified",
        lambda email: True,
    )


def register_test_user(client):
    suffix = uuid.uuid4().hex[:12]

    payload = {
        "username": f"reset_{suffix}",
        "email": f"reset_{suffix}@example.com",
        "password": "OldPassword123",
    }

    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201

    return payload


def request_reset(client, email, monkeypatch):
    captured = {}

    def fake_send_email(recipient, reset_url):
        captured["recipient"] = recipient
        captured["reset_url"] = reset_url

    monkeypatch.setattr(
        "app.services.password_reset_service.send_password_reset_email",
        fake_send_email,
    )

    response = client.post(
        "/api/auth/forgot-password",
        json={"email": email},
    )

    return response, captured


def extract_token(reset_url):
    return parse_qs(urlparse(reset_url).query)["token"][0]


def test_forgot_password_creates_hashed_token(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)

    response, captured = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    assert response.status_code == 202
    assert response.json() == GENERIC_RESET_RESPONSE
    assert captured["recipient"] == user_data["email"]

    token = extract_token(captured["reset_url"])
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    reset_record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )

    assert reset_record is not None
    assert reset_record.token_hash == token_hash
    assert reset_record.token_hash != token
    assert len(reset_record.token_hash) == 64
    assert reset_record.used_at is None
    assert reset_record.expires_at > datetime.now(UTC)


def test_forgot_password_unknown_email_returns_same_response(
    client,
    monkeypatch,
):
    user_data = register_test_user(client)

    registered_response, registered_email = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    unknown_response, unknown_email = request_reset(
        client,
        f"unknown_{uuid.uuid4().hex}@example.com",
        monkeypatch,
    )

    assert registered_response.status_code == 202
    assert unknown_response.status_code == 202

    assert registered_response.json() == GENERIC_RESET_RESPONSE
    assert unknown_response.json() == GENERIC_RESET_RESPONSE

    assert registered_response.json() == unknown_response.json()

    assert registered_email["recipient"] == user_data["email"]
    assert unknown_email == {}


def test_successful_reset_invalidates_all_previous_tokens(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)

    first_response, first_email = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    assert first_response.status_code == 202

    first_token = extract_token(first_email["reset_url"])
    first_hash = hashlib.sha256(first_token.encode()).hexdigest()

    second_response, second_email = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    assert second_response.status_code == 202

    second_token = extract_token(second_email["reset_url"])
    second_hash = hashlib.sha256(second_token.encode()).hexdigest()

    assert second_token != first_token

    first_record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == first_hash)
    )

    assert first_record is not None
    assert first_record.used_at is None

    response = client.post(
        "/api/auth/reset-password",
        json={
            "token": second_token,
            "new_password": "NewSecurePassword456",
        },
    )

    assert response.status_code == 200

    db_session.expire_all()

    records = db_session.scalars(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash.in_([first_hash, second_hash])
        )
    ).all()

    assert len(records) == 2
    assert all(record.used_at is not None for record in records)

    response = client.post(
        "/api/auth/reset-password",
        json={
            "token": first_token,
            "new_password": "AnotherPassword789",
        },
    )

    assert response.status_code == 400


def test_reset_password_successfully_updates_password(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)

    login_response = client.post(
        "/api/auth/login",
        json={
            "email": user_data["email"],
            "password": user_data["password"],
        },
    )

    assert login_response.status_code == 200

    old_refresh_token = login_response.cookies.get("refresh_token")
    assert old_refresh_token is not None

    _, captured = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    token = extract_token(captured["reset_url"])
    new_password = "NewSecurePassword456"

    response = client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": new_password,
        },
    )

    assert response.status_code == 200

    db_session.expire_all()

    user = db_session.scalar(select(User).where(User.username == user_data["username"]))

    assert user is not None

    # Verify that the existing Argon2 password hashing is reused.
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password(new_password, user.password_hash)
    assert not verify_password(
        user_data["password"],
        user.password_hash,
    )

    # Previously issued refresh tokens must be invalidated.
    assert user.token_version == 1

    client.cookies.set(
        "refresh_token",
        old_refresh_token,
        path="/api/auth",
    )

    refresh_response = client.post("/api/auth/refresh")

    assert refresh_response.status_code == 401

    # The old password must no longer authenticate the user.
    old_password_response = client.post(
        "/api/auth/login",
        json={
            "email": user_data["email"],
            "password": user_data["password"],
        },
    )

    assert old_password_response.status_code == 401

    # The new password must authenticate successfully.
    new_password_response = client.post(
        "/api/auth/login",
        json={
            "email": user_data["email"],
            "password": new_password,
        },
    )

    assert new_password_response.status_code == 200
    assert new_password_response.json()["access_token"]

    new_refresh_token = new_password_response.cookies.get("refresh_token")

    assert new_refresh_token is not None
    assert new_refresh_token != old_refresh_token

    # Refresh sessions created after the reset must remain valid.
    new_refresh_response = client.post("/api/auth/refresh")

    assert new_refresh_response.status_code == 200
    assert new_refresh_response.json()["access_token"]


def test_reset_password_rejects_invalid_token(client):
    response = client.post(
        "/api/auth/reset-password",
        json={
            "token": ("invalid-token-that-is-long-enough-to-pass-validation"),
            "new_password": "NewSecurePassword456",
        },
    )

    assert response.status_code == 400

    assert response.json()["detail"]["code"] == "INVALID_OR_EXPIRED_RESET_TOKEN"


def test_reset_password_rejects_expired_token(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)

    _, captured = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    token = extract_token(captured["reset_url"])
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    reset_record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )

    assert reset_record is not None

    reset_record.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    db_session.flush()

    response = client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "NewSecurePassword456",
        },
    )

    assert response.status_code == 400

    assert response.json()["detail"]["code"] == "INVALID_OR_EXPIRED_RESET_TOKEN"


def test_reset_password_rejects_reused_token(
    client,
    monkeypatch,
):
    user_data = register_test_user(client)

    _, captured = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    token = extract_token(captured["reset_url"])

    first_response = client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "NewSecurePassword456",
        },
    )

    assert first_response.status_code == 200

    second_response = client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "AnotherSecurePassword789",
        },
    )

    assert second_response.status_code == 400

    assert second_response.json()["detail"]["code"] == "INVALID_OR_EXPIRED_RESET_TOKEN"


def test_reset_password_rejects_short_password(client):
    response = client.post(
        "/api/auth/reset-password",
        json={
            "token": "a" * 43,
            "new_password": "short",
        },
    )

    assert response.status_code == 422


def test_forgot_password_unverified_recipient(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)

    monkeypatch.setattr(
        "app.services.password_reset_service.is_email_verified",
        lambda email: False,
    )

    response, captured = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    assert response.status_code == 202
    assert response.json() == GENERIC_RESET_RESPONSE
    assert captured == {}

    unknown_response, _ = request_reset(
        client,
        f"unknown_{uuid.uuid4().hex}@example.com",
        monkeypatch,
    )

    assert unknown_response.status_code == 202
    assert response.json() == unknown_response.json()

    user = db_session.scalar(select(User).where(User.email == user_data["email"]))

    assert user is not None

    reset_record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
    )

    assert reset_record is None


def test_forgot_password_handles_ses_failure(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)

    def fail_verification(email):
        raise EmailVerificationError("SES unavailable")

    monkeypatch.setattr(
        "app.services.password_reset_service.is_email_verified",
        fail_verification,
    )

    response, captured = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    assert response.status_code == 202
    assert response.json() == GENERIC_RESET_RESPONSE
    assert captured == {}

    unknown_response, _ = request_reset(
        client,
        f"unknown_{uuid.uuid4().hex}@example.com",
        monkeypatch,
    )

    assert unknown_response.status_code == 202
    assert response.json() == unknown_response.json()

    user = db_session.scalar(select(User).where(User.email == user_data["email"]))

    assert user is not None

    reset_record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
    )

    assert reset_record is None


def test_reset_token_committed_before_email(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)
    events = []

    original_commit = db_session.commit

    def tracked_commit():
        original_commit()
        events.append("commit")

    def fake_send_email(recipient, reset_url):
        events.append("email")

        token = extract_token(reset_url)
        token_hash = hashlib.sha256(token.encode()).hexdigest()

        record = db_session.scalar(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_hash
            )
        )

        assert record is not None
        assert record.used_at is None

    monkeypatch.setattr(
        db_session,
        "commit",
        tracked_commit,
    )

    monkeypatch.setattr(
        "app.services.password_reset_service.send_password_reset_email",
        fake_send_email,
    )

    response = client.post(
        "/api/auth/forgot-password",
        json={"email": user_data["email"]},
    )

    assert response.status_code == 202
    assert response.json() == GENERIC_RESET_RESPONSE
    assert events == ["commit", "email"]


def test_forgot_password_commit_failure_does_not_send_email(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)

    def fail_commit():
        # Flush first to simulate failure after SQL execution.
        db_session.flush()
        raise SQLAlchemyError("Simulated commit failure")

    monkeypatch.setattr(
        db_session,
        "commit",
        fail_commit,
    )

    response, captured = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    assert response.status_code == 202
    assert response.json() == GENERIC_RESET_RESPONSE
    assert captured == {}

    user = db_session.scalar(select(User).where(User.email == user_data["email"]))

    assert user is not None

    reset_record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
    )

    assert reset_record is None


def test_forgot_password_smtp_failure_invalidates_token(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)
    captured = {}

    def fail_email(recipient, reset_url):
        captured["token"] = extract_token(reset_url)
        raise EmailDeliveryError("Simulated SMTP failure")

    monkeypatch.setattr(
        "app.services.password_reset_service.send_password_reset_email",
        fail_email,
    )

    response = client.post(
        "/api/auth/forgot-password",
        json={"email": user_data["email"]},
    )

    assert response.status_code == 202
    assert response.json() == GENERIC_RESET_RESPONSE
    assert "token" in captured

    token_hash = hashlib.sha256(captured["token"].encode()).hexdigest()

    db_session.expire_all()

    record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )

    assert record is not None
    assert record.used_at is not None

    reset_response = client.post(
        "/api/auth/reset-password",
        json={
            "token": captured["token"],
            "new_password": "NewSecurePassword456",
        },
    )

    assert reset_response.status_code == 400


def test_smtp_failure_preserves_previous_valid_token(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)

    first_response, first_email = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    assert first_response.status_code == 202

    first_token = extract_token(first_email["reset_url"])
    first_hash = hashlib.sha256(first_token.encode()).hexdigest()

    def fail_email(recipient, reset_url):
        raise EmailDeliveryError("Simulated SMTP failure")

    monkeypatch.setattr(
        "app.services.password_reset_service.send_password_reset_email",
        fail_email,
    )

    second_response = client.post(
        "/api/auth/forgot-password",
        json={"email": user_data["email"]},
    )

    assert second_response.status_code == 202
    assert second_response.json() == GENERIC_RESET_RESPONSE

    db_session.expire_all()

    first_record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == first_hash)
    )

    assert first_record is not None
    assert first_record.used_at is None

    reset_response = client.post(
        "/api/auth/reset-password",
        json={
            "token": first_token,
            "new_password": "NewSecurePassword456",
        },
    )

    assert reset_response.status_code == 200


def test_reset_token_has_thirty_minute_expiry(
    client,
    db_session,
    monkeypatch,
):
    user_data = register_test_user(client)

    before_request = datetime.now(UTC)

    response, captured = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    after_request = datetime.now(UTC)

    assert response.status_code == 202

    token = extract_token(captured["reset_url"])
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )

    assert record is not None

    assert (
        before_request + timedelta(minutes=30)
        <= record.expires_at
        <= after_request + timedelta(minutes=30)
    )


@pytest.mark.parametrize(
    "invalid_password",
    ["short", "a" * 129],
)
def test_invalid_password_does_not_consume_reset_token(
    client,
    db_session,
    monkeypatch,
    invalid_password,
):
    user_data = register_test_user(client)

    _, captured = request_reset(
        client,
        user_data["email"],
        monkeypatch,
    )

    token = extract_token(captured["reset_url"])

    response = client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": invalid_password,
        },
    )

    assert response.status_code == 422

    token_hash = hashlib.sha256(token.encode()).hexdigest()

    record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )

    assert record is not None
    assert record.used_at is None

    valid_response = client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "NewSecurePassword456",
        },
    )

    assert valid_response.status_code == 200


def test_registration_succeeds_when_ses_unavailable(
    client,
    monkeypatch,
):
    def fail_verification(email):
        raise EmailVerificationError("SES unavailable")

    monkeypatch.setattr(
        "app.api.auth.request_email_verification",
        fail_verification,
    )

    user_data = register_test_user(client)

    response = client.post(
        "/api/auth/login",
        json={
            "email": user_data["email"],
            "password": user_data["password"],
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"]
