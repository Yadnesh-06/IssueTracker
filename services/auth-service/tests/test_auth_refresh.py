import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import jwt
import pytest
from app.core.config import get_settings
from app.models.refresh_session import RefreshSession
from app.models.user import User, UserStatus
from common.auth import verify_access_token
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

COOKIE_NAME = "refresh_token"
REFRESH_URL = "/api/auth/refresh"


def register_and_login(client):
    """Register a user and log in using email-based authentication."""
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

    login = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert login.status_code == 200
    assert COOKIE_NAME in login.cookies
    assert "refresh_token" not in login.json()

    return registration.json(), {
        **login.json(),
        "refresh_token": login.cookies[COOKIE_NAME],
    }


def set_refresh_cookie(client, token):
    """Replace existing cookies with the refresh token being tested."""

    client.cookies.clear()

    client.cookies.set(
        COOKIE_NAME,
        token,
        domain="testserver",
        path="/api/auth",
    )


def test_valid_refresh_token_issues_new_token_pair(client):
    user, login = register_and_login(client)

    response = client.post(REFRESH_URL)

    assert response.status_code == 200

    data = response.json()

    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert "refresh" not in data
    assert "refresh_token" not in data

    assert COOKIE_NAME in response.cookies

    settings = get_settings()
    public_key = (settings.JWT_PRIVATE_KEY_PATH.parent / "public.pem").read_bytes()

    access = jwt.decode(
        data["access_token"],
        public_key,
        algorithms=["RS256"],
    )

    refresh = jwt.decode(
        response.cookies[COOKIE_NAME],
        public_key,
        algorithms=["RS256"],
    )

    assert access["sub"] == user["id"]
    assert refresh["sub"] == user["id"]

    assert access["username"] == user["username"]
    assert refresh["username"] == user["username"]

    assert access["type"] == "access"
    assert refresh["type"] == "refresh"

    assert access["exp"] - access["iat"] == 15 * 60
    assert refresh["exp"] - refresh["iat"] == 7 * 24 * 60 * 60

    set_cookie = response.headers["set-cookie"].lower()

    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "path=/api/auth" in set_cookie
    assert "max-age=" not in set_cookie
    assert "expires=" not in set_cookie

    assert login["refresh_token"]


def test_access_token_cannot_be_used_for_refresh(client):
    _, login = register_and_login(client)

    set_refresh_cookie(client, login["access_token"])

    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_malformed_refresh_token_is_rejected(client):
    set_refresh_cookie(client, "not-a-valid-jwt")

    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_expired_refresh_token_is_rejected(client):
    user, _ = register_and_login(client)

    settings = get_settings()
    private_key = settings.JWT_PRIVATE_KEY_PATH.read_bytes()

    now = datetime.now(UTC)

    expired_token = jwt.encode(
        {
            "sub": user["id"],
            "username": user["username"],
            "iat": now - timedelta(days=8),
            "exp": now - timedelta(days=1),
            "type": "refresh",
        },
        private_key,
        algorithm="RS256",
    )

    set_refresh_cookie(client, expired_token)

    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


@pytest.mark.parametrize(
    "user_status",
    [UserStatus.DISABLED, UserStatus.DELETED],
)
def test_inactive_user_cannot_refresh(
    client,
    db_session,
    user_status,
):
    user_data, login = register_and_login(client)

    user = db_session.scalar(select(User).where(User.id == uuid.UUID(user_data["id"])))

    assert user is not None

    user.status = user_status
    db_session.flush()

    set_refresh_cookie(client, login["refresh_token"])

    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_refresh_rejects_invalid_signature(client):
    user, _ = register_and_login(client)

    other_private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    private_pem = other_private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    now = datetime.now(UTC)

    token = jwt.encode(
        {
            "sub": user["id"],
            "username": user["username"],
            "iat": now,
            "exp": now + timedelta(days=7),
            "type": "refresh",
        },
        private_pem,
        algorithm="RS256",
    )

    set_refresh_cookie(client, token)

    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


@pytest.mark.parametrize(
    "missing_claim",
    ["sub", "username", "iat", "exp", "type"],
)
def test_refresh_rejects_missing_claim(client, missing_claim):
    user, _ = register_and_login(client)

    settings = get_settings()
    private_key = settings.JWT_PRIVATE_KEY_PATH.read_bytes()

    now = datetime.now(UTC)

    payload = {
        "sub": user["id"],
        "username": user["username"],
        "iat": now,
        "exp": now + timedelta(days=7),
        "type": "refresh",
    }

    del payload[missing_claim]

    token = jwt.encode(
        payload,
        private_key,
        algorithm="RS256",
    )

    set_refresh_cookie(client, token)

    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_refresh_rejects_nonexistent_user(client):
    settings = get_settings()
    private_key = settings.JWT_PRIVATE_KEY_PATH.read_bytes()

    now = datetime.now(UTC)

    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "username": "nonexistent_user",
            "iat": now,
            "exp": now + timedelta(days=7),
            "type": "refresh",
        },
        private_key,
        algorithm="RS256",
    )

    set_refresh_cookie(client, token)

    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_refreshed_access_token_works_with_shared_auth(client):
    user, _ = register_and_login(client)

    response = client.post(REFRESH_URL)

    assert response.status_code == 200

    access_token = response.json()["access_token"]

    settings = get_settings()

    public_key = (settings.JWT_PRIVATE_KEY_PATH.parent / "public.pem").read_text()

    with patch.dict(
        "os.environ",
        {"JWT_PUBLIC_KEY": public_key},
    ):
        current_user = verify_access_token(access_token)

    assert str(current_user.id) == user["id"]
    assert current_user.username == user["username"]


def test_old_refresh_token_cannot_be_reused(client):
    """A consumed refresh token cannot be used again."""

    _, login = register_and_login(client)

    original_refresh_token = login["refresh_token"]

    # Use the cookie automatically stored during login.
    first_response = client.post(REFRESH_URL)

    assert first_response.status_code == 200
    assert first_response.json()["access_token"]

    # Replace the new cookie with the consumed token.
    set_refresh_cookie(client, original_refresh_token)

    second_response = client.post(REFRESH_URL)

    assert second_response.status_code == 401
    assert second_response.json()["detail"]["code"] == "INVALID_TOKEN"

    assert "max-age=0" in second_response.headers["set-cookie"].lower()


def test_refresh_without_cookie_is_rejected(client):
    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_invalid_refresh_clears_cookie(client):
    """Invalid refresh tokens must return 401 and clear the cookie."""

    register_and_login(client)

    # Remove the valid cookie established during login.
    client.cookies.clear()

    # Send an invalid token in the HTTP Cookie header.
    # This avoids introducing a second cookie into the cookie jar.
    response = client.post(
        REFRESH_URL,
        headers={
            "Cookie": "refresh_token=invalid-refresh-token",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"

    # Verify that the backend instructs the browser to delete the cookie.
    set_cookie = response.headers["set-cookie"].lower()

    assert "refresh_token=" in set_cookie
    assert "max-age=0" in set_cookie
    assert "httponly" in set_cookie
    assert "path=/api/auth" in set_cookie

    # The browser session has no valid refresh token.
    subsequent_response = client.post(REFRESH_URL)

    assert subsequent_response.status_code == 401
    assert subsequent_response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_logout_clears_refresh_cookie(client):
    register_and_login(client)

    assert COOKIE_NAME in client.cookies

    response = client.post("/api/auth/logout")

    assert response.status_code == 204

    set_cookie = response.headers["set-cookie"].lower()

    assert "refresh_token=" in set_cookie
    assert "max-age=0" in set_cookie
    assert "httponly" in set_cookie

    assert COOKIE_NAME not in client.cookies

    refresh_response = client.post(REFRESH_URL)

    assert refresh_response.status_code == 401
    assert refresh_response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_logout_revokes_refresh_session_in_database(
    client,
    db_session,
):
    """Logout must revoke the active refresh session."""

    _, login = register_and_login(client)

    refresh_token = login["refresh_token"]

    from app.services.refresh_session_service import hash_refresh_token

    session = db_session.scalar(
        select(RefreshSession).where(
            RefreshSession.token_hash == hash_refresh_token(refresh_token)
        )
    )

    assert session is not None
    assert session.used_at is None
    assert session.revoked_at is None

    response = client.post("/api/auth/logout")

    assert response.status_code == 204

    db_session.refresh(session)

    assert session.revoked_at is not None

    # Reintroduce the revoked token deliberately.
    set_refresh_cookie(client, refresh_token)

    refresh_response = client.post(REFRESH_URL)

    assert refresh_response.status_code == 401
    assert refresh_response.json()["detail"]["code"] == "INVALID_TOKEN"
