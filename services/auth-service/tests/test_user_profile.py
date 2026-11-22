import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from app.core.config import get_settings
from app.core.security import (
    create_refresh_token,
    load_private_key,
    verify_refresh_token,
)
from app.main import app
from app.models.outbox import OutboxEvent
from app.models.user import User, UserStatus
from app.services.refresh_session_service import create_refresh_session
from common.auth import CurrentUser, get_current_user
from sqlalchemy import func, select


def create_user(db_session, status=UserStatus.ACTIVE):
    suffix = uuid.uuid4().hex[:10]

    user = User(
        username=f"profile{suffix}",
        email=f"profile{suffix}@example.com",
        display_name="Original Name",
        password_hash="test-password-hash",
        status=status,
    )

    db_session.add(user)
    db_session.flush()

    return user


def authenticate_client(client, user):
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=user.id,
        username=user.username,
    )


def outbox_count(db_session):
    return db_session.scalar(select(func.count()).select_from(OutboxEvent))


# --------------------------------------------------
# Retrieve profile
# --------------------------------------------------


def test_get_own_profile(client, db_session):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.get("/api/users/me")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == str(user.id)
    assert data["username"] == user.username
    assert data["email"] == user.email
    assert data["display_name"] == "Original Name"
    assert data["status"] == "active"

    assert "password_hash" not in data


def test_get_profile_without_authentication_returns_401(client):
    response = client.get("/api/users/me")

    assert response.status_code == 401


def test_get_profile_for_missing_user_returns_404(client):
    user_id = uuid.uuid4()

    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=user_id,
        username="missinguser",
    )

    response = client.get("/api/users/me")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "USER_NOT_FOUND"


# --------------------------------------------------
# Update profile
# --------------------------------------------------


def test_update_own_display_name(client, db_session):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.patch(
        "/api/users/me",
        json={"display_name": "Updated Name"},
        headers={"X-Request-ID": "profile-update-001"},
    )

    assert response.status_code == 200
    assert response.json()["display_name"] == "Updated Name"

    updated_user = db_session.get(User, user.id)

    assert updated_user.display_name == "Updated Name"

    event = db_session.execute(
        select(OutboxEvent).where(
            OutboxEvent.type == "user.updated",
            OutboxEvent.payload["payload"]["user_id"].as_string() == str(user.id),
        )
    ).scalar_one()

    assert event is not None
    assert event.payload["type"] == "user.updated"
    assert event.payload["version"] == 1
    assert event.payload["payload"]["user_id"] == str(user.id)
    assert event.payload["payload"]["display_name"] == "Updated Name"
    assert event.payload["meta"]["request_id"] == "profile-update-001"
    assert event.payload["payload"]["username"] == user.username
    assert event.payload["payload"]["status"] == "active"


@pytest.mark.parametrize("display_name", [None, "", "   "])
def test_display_name_can_be_cleared(client, db_session, display_name):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.patch(
        "/api/users/me",
        json={"display_name": display_name},
    )

    assert response.status_code == 200
    assert response.json()["display_name"] is None
    assert db_session.get(User, user.id).display_name is None


def test_update_without_authentication_returns_401(client):
    response = client.patch(
        "/api/users/me",
        json={"display_name": "Updated Name"},
    )

    assert response.status_code == 401


def test_update_rejects_username_and_email(client, db_session):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.patch(
        "/api/users/me",
        json={
            "display_name": "Updated Name",
            "username": "newusername",
            "email": "new@example.com",
        },
    )

    assert response.status_code == 422

    updated_user = db_session.get(User, user.id)

    assert updated_user.display_name == "Original Name"


@pytest.mark.parametrize(
    "display_name",
    [
        "a" * 101,
    ],
)
def test_invalid_display_name_returns_422(
    client,
    db_session,
    display_name,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.patch(
        "/api/users/me",
        json={"display_name": display_name},
    )

    assert response.status_code == 422


def test_unchanged_display_name_does_not_create_event(
    client,
    db_session,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    initial_count = outbox_count(db_session)

    response = client.patch(
        "/api/users/me",
        json={"display_name": "Original Name"},
    )

    assert response.status_code == 200
    assert outbox_count(db_session) == initial_count


# --------------------------------------------------
# Account status restrictions
# --------------------------------------------------


@pytest.mark.parametrize(
    "account_status",
    [
        UserStatus.DISABLED,
        UserStatus.DELETED,
    ],
)
def test_inactive_user_cannot_retrieve_profile(
    client,
    db_session,
    account_status,
):
    user = create_user(db_session, status=account_status)
    authenticate_client(client, user)

    response = client.get("/api/users/me")

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ACCOUNT_NOT_ACTIVE"


@pytest.mark.parametrize(
    "account_status",
    [
        UserStatus.DISABLED,
        UserStatus.DELETED,
    ],
)
def test_inactive_user_cannot_update_profile(
    client,
    db_session,
    account_status,
):
    user = create_user(db_session, status=account_status)
    authenticate_client(client, user)

    response = client.patch(
        "/api/users/me",
        json={"display_name": "Updated Name"},
    )

    assert response.status_code == 403

    updated_user = db_session.get(User, user.id)

    assert updated_user.display_name == "Original Name"


# --------------------------------------------------
# Soft-delete account (US-009 AC1–AC5)
# --------------------------------------------------


def test_delete_own_account(client, db_session):
    user = create_user(db_session)
    user_id = user.id
    original_password_hash = user.password_hash

    authenticate_client(client, user)

    response = client.delete(
        "/api/users/me",
        headers={"X-Request-ID": "account-delete-001"},
    )

    # AC1: Account is soft-deleted, not physically removed.
    assert response.status_code == 204
    assert response.content == b""

    deleted_user = db_session.get(User, user_id)

    assert deleted_user is not None
    assert deleted_user.id == user_id
    assert deleted_user.status == UserStatus.DELETED
    assert deleted_user.deleted_at is not None

    # AC2: Email and display name are cleared.
    assert deleted_user.email is None
    assert deleted_user.display_name is None

    # AC3: Username is replaced with deleted-<id>.
    assert deleted_user.username == f"deleted-{user_id}"

    # AC4: Original user ID is retained.
    assert deleted_user.id == user_id

    # Password hash is not unnecessarily modified.
    assert deleted_user.password_hash == original_password_hash

    # AC5: user.deleted event is stored in the transactional outbox.
    event = db_session.scalar(
        select(OutboxEvent).where(OutboxEvent.type == "user.deleted")
    )

    assert event is not None
    assert event.payload["type"] == "user.deleted"
    assert event.payload["version"] == 1
    assert event.payload["payload"]["user_id"] == str(user_id)
    assert event.payload["meta"]["request_id"] == "account-delete-001"


def test_delete_account_without_authentication_returns_401(client):
    response = client.delete("/api/users/me")

    assert response.status_code == 401


def test_delete_account_for_missing_user_returns_404(client):
    user_id = uuid.uuid4()

    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=user_id,
        username="missinguser",
    )

    response = client.delete("/api/users/me")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "USER_NOT_FOUND"


@pytest.mark.parametrize(
    "account_status",
    [
        UserStatus.DISABLED,
        UserStatus.DELETED,
    ],
)
def test_inactive_user_cannot_delete_account(
    client,
    db_session,
    account_status,
):
    user = create_user(db_session, status=account_status)
    original_username = user.username

    authenticate_client(client, user)

    response = client.delete("/api/users/me")

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ACCOUNT_NOT_ACTIVE"

    unchanged_user = db_session.get(User, user.id)

    assert unchanged_user.username == original_username
    assert unchanged_user.status == account_status


# --------------------------------------------------
# Refresh token restrictions (US-009 AC6)
# --------------------------------------------------


def test_active_user_can_refresh_access_token(client, db_session):
    user = create_user(db_session)

    refresh_token = create_refresh_token(
        user_id=user.id,
        username=user.username,
    )

    create_refresh_session(
        db_session,
        user_id=user.id,
        token=refresh_token,
    )
    db_session.commit()

    client.cookies.set(
        "refresh_token",
        refresh_token,
        path="/api/auth",
    )

    response = client.post("/api/auth/refresh")

    assert response.status_code == 200

    data = response.json()
    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert "refresh_token" not in data

    new_refresh_token = response.cookies["refresh_token"]
    assert new_refresh_token != refresh_token
    assert verify_refresh_token(new_refresh_token) == user.id


@pytest.mark.parametrize(
    "account_status",
    [
        UserStatus.DISABLED,
        UserStatus.DELETED,
    ],
)
def test_inactive_user_cannot_refresh_token(
    client,
    db_session,
    account_status,
):
    user = create_user(db_session, status=account_status)

    refresh_token = create_refresh_token(
        user_id=user.id,
        username=user.username,
    )

    create_refresh_session(
        db_session,
        user_id=user.id,
        token=refresh_token,
    )
    db_session.commit()

    client.cookies.set(
        "refresh_token",
        refresh_token,
        path="/api/auth",
    )

    response = client.post("/api/auth/refresh")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_invalid_refresh_token_is_rejected(client):
    client.cookies.set(
        "refresh_token",
        "invalid-token",
        path="/api/auth",
    )

    response = client.post("/api/auth/refresh")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_expired_refresh_token_is_rejected(client, db_session):
    user = create_user(db_session)
    settings = get_settings()
    now = datetime.now(UTC)

    expired_token = jwt.encode(
        {
            "sub": str(user.id),
            "username": user.username,
            "type": "refresh",
            "jti": str(uuid.uuid4()),
            "iat": now - timedelta(days=2),
            "exp": now - timedelta(days=1),
        },
        load_private_key(),
        algorithm=settings.JWT_ALGORITHM,
    )

    client.cookies.set(
        "refresh_token",
        expired_token,
        path="/api/auth",
    )

    response = client.post("/api/auth/refresh")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_delete_account_rolls_back_when_outbox_insert_fails(
    db_session,
    monkeypatch,
):
    from app.services import user_service

    user = create_user(db_session)
    user_id = user.id
    db_session.commit()
    initial_outbox_count = outbox_count(db_session)

    original_add = db_session.add

    def fail_outbox_insert(instance, _warn=True):
        if isinstance(instance, OutboxEvent):
            raise TypeError("Simulated outbox insert failure")
        return original_add(instance, _warn=_warn)

    monkeypatch.setattr(db_session, "add", fail_outbox_insert)

    with pytest.raises(TypeError, match="Simulated outbox insert failure"):
        user_service.delete_user_account(db_session, user_id)

    db_session.expire_all()
    unchanged_user = db_session.get(User, user_id)

    assert unchanged_user is not None
    assert unchanged_user.status == UserStatus.ACTIVE
    assert unchanged_user.email is not None
    assert unchanged_user.display_name == "Original Name"
    assert unchanged_user.username != f"deleted-{user_id}"
    assert outbox_count(db_session) == initial_outbox_count
