
import uuid

import pytest
from sqlalchemy import func, select

from app.models.outbox import OutboxEvent
from app.models.user import User


def registration_payload(**overrides):
    suffix = uuid.uuid4().hex[:10]

    payload = {
        "username": f"testuser{suffix}",
        "email": f"testuser{suffix}@example.com",
        "password": "Password123",
        "display_name": "Test User",
    }

    payload.update(overrides)
    return payload


def outbox_count(db):
    return db.scalar(
        select(func.count()).select_from(OutboxEvent)
    )


# --------------------------------------------------
# Successful registration
# --------------------------------------------------

def test_register_user_success(client, db_session):
    payload = registration_payload()

    response = client.post(
        "/api/auth/register",
        json=payload,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["username"] == payload["username"]
    assert data["email"] == payload["email"]
    assert data["display_name"] == "Test User"
    assert data["status"] == "active"

    assert "id" in data
    assert "created_at" in data
    assert "password" not in data
    assert "password_hash" not in data

    user = db_session.scalar(
        select(User).where(
            User.username == payload["username"]
        )
    )

    assert user is not None


def test_register_user_without_display_name(client):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(display_name=None),
    )

    assert response.status_code == 201
    assert response.json()["display_name"] is None


def test_register_user_normalizes_email(client, db_session):
    payload = registration_payload()
    original_email = payload["email"]
    payload["email"] = original_email.upper()

    response = client.post(
        "/api/auth/register",
        json=payload,
    )

    assert response.status_code == 201
    assert response.json()["email"] == original_email

    user = db_session.scalar(
        select(User).where(
            User.username == payload["username"]
        )
    )

    assert user is not None
    assert user.email == original_email


def test_register_user_trims_display_name(client):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(
            display_name="  Test User  "
        ),
    )

    assert response.status_code == 201
    assert response.json()["display_name"] == "Test User"


# --------------------------------------------------
# Username validation
# --------------------------------------------------

def test_duplicate_username_returns_409(client):
    first_payload = registration_payload()

    first = client.post(
        "/api/auth/register",
        json=first_payload,
    )

    assert first.status_code == 201

    second_payload = registration_payload(
        username=first_payload["username"]
    )

    second = client.post(
        "/api/auth/register",
        json=second_payload,
    )

    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "USERNAME_TAKEN"


def test_username_uniqueness_is_case_insensitive(client):
    suffix = uuid.uuid4().hex[:10]
    username = f"TestUser{suffix}"

    first = client.post(
        "/api/auth/register",
        json=registration_payload(username=username),
    )

    assert first.status_code == 201

    second = client.post(
        "/api/auth/register",
        json=registration_payload(
            username=username.lower(),
        ),
    )

    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "USERNAME_TAKEN"


@pytest.mark.parametrize(
    "username",
    [
        "ab",
        "invalid-user",
        "invalid.user",
        "invalid user",
        "invalid@user",
        "user!",
        "",
        "a" * 31,
    ],
)
def test_invalid_username_returns_422(client, username):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(username=username),
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "username",
    [
        "abc",
        "a" * 30,
        "user_123",
        "User123",
    ],
)
def test_valid_username_boundaries(client, username):
    payload = registration_payload(username=username)

    response = client.post(
        "/api/auth/register",
        json=payload,
    )

    assert response.status_code == 201


# --------------------------------------------------
# Email validation
# --------------------------------------------------

def test_duplicate_email_returns_409(client):
    first_payload = registration_payload()

    first = client.post(
        "/api/auth/register",
        json=first_payload,
    )

    assert first.status_code == 201

    second = client.post(
        "/api/auth/register",
        json=registration_payload(
            email=first_payload["email"],
        ),
    )

    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "EMAIL_TAKEN"


@pytest.mark.parametrize(
    "email",
    [
        "invalid-email",
        "missing-domain@",
        "@missing-user.com",
        "invalid@",
    ],
)
def test_invalid_email_returns_422(client, email):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(email=email),
    )

    assert response.status_code == 422


# --------------------------------------------------
# Password validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "password",
    [
        "short",
        "a" * 129,
        "",
    ],
)
def test_invalid_password_returns_422(client, password):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(password=password),
    )

    assert response.status_code == 422


def test_minimum_password_length_is_accepted(client):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(password="12345678"),
    )

    assert response.status_code == 201


def test_maximum_password_length_is_accepted(client):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(password="a" * 128),
    )

    assert response.status_code == 201


# --------------------------------------------------
# Display name validation
# --------------------------------------------------

def test_empty_display_name_returns_422(client):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(display_name="   "),
    )

    assert response.status_code == 422


def test_display_name_over_100_characters_returns_422(client):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(display_name="a" * 101),
    )

    assert response.status_code == 422


def test_display_name_of_100_characters_is_accepted(client):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(display_name="a" * 100),
    )

    assert response.status_code == 201


# --------------------------------------------------
# Outbox side effects
# --------------------------------------------------

def test_duplicate_registration_does_not_create_event(
    client,
    db_session,
):
    first_payload = registration_payload()

    first = client.post(
        "/api/auth/register",
        json=first_payload,
    )

    assert first.status_code == 201

    initial_count = outbox_count(db_session)

    second = client.post(
        "/api/auth/register",
        json=registration_payload(
            username=first_payload["username"],
            email=f"different-{uuid.uuid4().hex[:10]}@example.com",
        ),
    )

    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "USERNAME_TAKEN"
    assert outbox_count(db_session) == initial_count


# --------------------------------------------------
# Health endpoint
# --------------------------------------------------

def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_validation_error_uses_project_error_code(client):
    response = client.post(
        "/api/auth/register",
        json=registration_payload(username="invalid@user"),
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


def test_missing_required_fields_returns_422(client):
    response = client.post(
        "/api/auth/register",
        json={},
    )

    assert response.status_code == 422
