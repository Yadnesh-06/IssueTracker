
import uuid

import pytest
from common.auth import CurrentUser, get_current_user
from sqlalchemy import func, select

from app.main import app
from app.models.outbox import OutboxEvent
from app.models.user import User, UserStatus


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
    return db_session.scalar(
        select(func.count()).select_from(OutboxEvent)
    )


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

    event = db_session.scalar(
        select(OutboxEvent).where(
            OutboxEvent.type == "user.updated"
        )
    )

    assert event is not None
    assert event.payload["type"] == "user.updated"
    assert event.payload["version"] == 1
    assert event.payload["payload"]["user_id"] == str(user.id)
    assert event.payload["payload"]["display_name"] == "Updated Name"
    assert event.payload["meta"]["request_id"] == "profile-update-001"
    assert event.payload["payload"]["username"] == user.username
    assert event.payload["payload"]["status"] == "active"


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
        "",
        "   ",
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
