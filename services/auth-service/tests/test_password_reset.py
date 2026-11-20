import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

from app.core.security import verify_password
from app.models.password_reset import PasswordResetToken
from app.models.user import User
from sqlalchemy import select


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
    assert captured["recipient"] == user_data["email"]

    token = extract_token(captured["reset_url"])
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    reset_record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )

    assert reset_record is not None
    assert reset_record.token_hash != token
    assert reset_record.used_at is None
    assert reset_record.expires_at > datetime.now(UTC)


def test_forgot_password_unknown_email_returns_same_response(
    client,
    monkeypatch,
):
    response, captured = request_reset(
        client,
        "unknown@example.com",
        monkeypatch,
    )

    assert response.status_code == 202
    assert response.json() == {
        "message": (
            "If an account exists for that email address, "
            "a password reset link will be sent."
        )
    }
    assert captured == {}


def test_forgot_password_invalidates_previous_token(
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

    first_record = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == first_hash)
    )

    assert first_record is not None
    assert first_record.used_at is not None

    second_token = extract_token(second_email["reset_url"])
    assert second_token != first_token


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

    user = db_session.scalar(select(User).where(User.username == user_data["username"]))

    assert user is not None
    assert verify_password(new_password, user.password_hash)
    assert not verify_password(user_data["password"], user.password_hash)
    assert user.token_version == 1

    refresh_response = client.post(
        "/api/auth/refresh",
        cookies={"refresh_token": old_refresh_token},
    )

    assert refresh_response.status_code == 401


def test_reset_password_rejects_invalid_token(client):
    response = client.post(
        "/api/auth/reset-password",
        json={
            "token": "invalid-token-that-is-long-enough-to-pass-validation",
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


def test_reset_password_rejects_short_password(client):
    response = client.post(
        "/api/auth/reset-password",
        json={
            "token": "a" * 43,
            "new_password": "short",
        },
    )

    assert response.status_code == 422
