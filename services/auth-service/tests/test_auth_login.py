import uuid

import jwt
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models.user import User, UserStatus


def test_login_issues_valid_rs256_tokens(client):
    username = f"user_{uuid.uuid4().hex[:12]}"
    password = "Password123"

    registration = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": password,
        },
    )

    assert registration.status_code == 201

    user_id = registration.json()["id"]

    response = client.post(
        "/api/auth/login",
        json={
            "username": username,
            "password": password,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["token_type"] == "bearer"
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["access_token"] != data["refresh_token"]

    settings = get_settings()

    # Tests use the public key, not the private key.
    public_key_path = (
        settings.JWT_PRIVATE_KEY_PATH.parent / "public.pem"
    )

    public_key = public_key_path.read_bytes()

    access = jwt.decode(
        data["access_token"],
        public_key,
        algorithms=["RS256"],
    )

    refresh = jwt.decode(
        data["refresh_token"],
        public_key,
        algorithms=["RS256"],
    )

    assert (
        jwt.get_unverified_header(
            data["access_token"]
        )["alg"] == "RS256"
    )

    assert (
        jwt.get_unverified_header(
            data["refresh_token"]
        )["alg"] == "RS256"
    )

    assert access["sub"] == user_id
    assert refresh["sub"] == user_id

    assert access["token_type"] == "access"
    assert refresh["token_type"] == "refresh"

    assert access["exp"] - access["iat"] == 15 * 60
    assert refresh["exp"] - refresh["iat"] == 7 * 24 * 60 * 60


def test_login_rejects_invalid_credentials(client):
    response = client.post(
        "/api/auth/login",
        json={
            "username": "nonexistent_user",
            "password": "WrongPassword123",
        },
    )

    assert response.status_code == 401

    assert (
        response.json()["detail"]["code"]
        == "INVALID_CREDENTIALS"
    )

def test_login_rejects_incorrect_password(client):
    username = f"user_{uuid.uuid4().hex[:12]}"

    registration = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "CorrectPassword123",
        },
    )

    assert registration.status_code == 201

    response = client.post(
        "/api/auth/login",
        json={
            "username": username,
            "password": "IncorrectPassword123",
        },
    )

    assert response.status_code == 401
    assert (
        response.json()["detail"]["code"]
        == "INVALID_CREDENTIALS"
    )

pytest.mark.parametrize(
    "user_status",
    [UserStatus.DISABLED, UserStatus.DELETED],
)

@pytest.mark.parametrize("user_status", [UserStatus.DISABLED, UserStatus.DELETED],)
def test_inactive_user_cannot_login(
    client,
    db_session,
    user_status,
):
    username = f"user_{uuid.uuid4().hex[:12]}"

    registration = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "Password123",
        },
    )

    assert registration.status_code == 201

    user = db_session.scalar(
        select(User).where(User.username == username)
    )

    assert user is not None

    user.status = user_status
    db_session.flush()

    response = client.post(
        "/api/auth/login",
        json={
            "username": username,
            "password": "Password123",
        },
    )

    assert response.status_code == 401
    assert (
        response.json()["detail"]["code"]
        == "INVALID_CREDENTIALS"
    )