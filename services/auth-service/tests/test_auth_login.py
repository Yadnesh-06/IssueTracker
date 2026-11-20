import uuid

import jwt
import pytest
from app.core.config import get_settings
from app.models.user import User, UserStatus
from sqlalchemy import select


def test_login_issues_valid_rs256_tokens(client):
    username = f"user_{uuid.uuid4().hex[:12]}"
    password = "Password123"
    email = f"{username}@example.com"

    registration = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
        },
    )

    assert registration.status_code == 201

    user_id = registration.json()["id"]

    response = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert response.status_code == 200

    data = response.json()

    # The access token is returned in JSON.
    assert data["token_type"] == "bearer"
    assert data["access_token"]

    # The refresh token must not be exposed in JSON.
    assert "refresh_token" not in data
    assert "refresh" not in data

    # The refresh token is stored in a browser cookie.
    assert "refresh_token" in response.cookies

    refresh_token = response.cookies["refresh_token"]
    access_token = data["access_token"]

    # Verify cookie security attributes.
    set_cookie = response.headers["set-cookie"].lower()

    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "path=/api/auth" in set_cookie

    # Session cookies must not have persistent expiry attributes.
    assert "max-age=" not in set_cookie
    assert "expires=" not in set_cookie

    settings = get_settings()

    public_key_path = settings.JWT_PRIVATE_KEY_PATH.parent / "public.pem"
    public_key = public_key_path.read_bytes()

    access = jwt.decode(
        access_token,
        public_key,
        algorithms=["RS256"],
    )

    refresh = jwt.decode(
        refresh_token,
        public_key,
        algorithms=["RS256"],
    )

    assert jwt.get_unverified_header(access_token)["alg"] == "RS256"
    assert jwt.get_unverified_header(refresh_token)["alg"] == "RS256"

    assert access["sub"] == user_id
    assert refresh["sub"] == user_id

    assert access["type"] == "access"
    assert refresh["type"] == "refresh"

    assert access["username"] == username
    assert refresh["username"] == username

    assert access["exp"] - access["iat"] == 15 * 60
    assert refresh["exp"] - refresh["iat"] == 7 * 24 * 60 * 60


def test_login_rejects_invalid_credentials(client):
    response = client.post(
        "/api/auth/login",
        json={
            "email": "nonexistent@example.com",
            "password": "WrongPassword123",
        },
    )

    assert response.status_code == 401

    assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


def test_login_rejects_incorrect_password(client):
    username = f"user_{uuid.uuid4().hex[:12]}"
    email = f"{username}@example.com"

    registration = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": "CorrectPassword123",
        },
    )

    assert registration.status_code == 201

    response = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": "IncorrectPassword123",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


@pytest.mark.parametrize(
    "user_status",
    [UserStatus.DISABLED, UserStatus.DELETED],
)
def test_inactive_user_cannot_login(
    client,
    db_session,
    user_status,
):
    username = f"user_{uuid.uuid4().hex[:12]}"
    email = f"{username}@example.com"

    registration = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": "Password123",
        },
    )

    assert registration.status_code == 201

    user = db_session.scalar(select(User).where(User.username == username))

    assert user is not None

    user.status = user_status
    db_session.flush()

    response = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": "Password123",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


def test_login_email_is_case_insensitive(client):
    username = f"user_{uuid.uuid4().hex[:12]}"
    email = f"{username}@example.com"
    password = "Password123"

    registration = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
        },
    )

    assert registration.status_code == 201

    response = client.post(
        "/api/auth/login",
        json={
            "email": email.upper(),
            "password": password,
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"]
    assert "refresh_token" in response.cookies


def test_login_accepts_username(client):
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

    response = client.post(
        "/api/auth/login",
        json={"email": username.upper(), "password": password},
    )

    assert response.status_code == 200
    assert response.json()["access_token"]
    assert "refresh_token" in response.cookies
