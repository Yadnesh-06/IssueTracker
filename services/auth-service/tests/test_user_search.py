import uuid

import pytest
from app.main import app
from app.models.user import User, UserStatus
from common.auth import CurrentUser, get_current_user


@pytest.fixture
def search_token():
    """Generate a unique search term for each test."""
    return f"srch{uuid.uuid4().hex[:12]}"


def create_user(
    db_session,
    username=None,
    display_name="Test User",
    status=UserStatus.ACTIVE,
):
    suffix = uuid.uuid4().hex[:12]

    user = User(
        username=username or f"search{suffix}",
        email=f"search{suffix}@example.com",
        display_name=display_name,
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


# --------------------------------------------------
# User search
# --------------------------------------------------


def test_search_matches_display_name(
    client,
    db_session,
    search_token,
):
    display_name = f"{search_token} Alice Johnson"

    user = create_user(
        db_session,
        display_name=display_name,
    )

    authenticate_client(client, user)

    response = client.get(
        f"/api/users/search?q={search_token}"
    )

    assert response.status_code == 200

    users = response.json()["users"]

    assert len(users) == 1
    assert users[0]["username"] == user.username
    assert users[0]["display_name"] == display_name


def test_search_display_name_is_case_insensitive(
    client,
    db_session,
    search_token,
):
    display_name = f"{search_token} Alice Johnson"

    user = create_user(
        db_session,
        display_name=display_name,
    )

    authenticate_client(client, user)

    response = client.get(
        f"/api/users/search?q={search_token.upper()}"
    )

    assert response.status_code == 200

    users = response.json()["users"]

    assert len(users) == 1
    assert users[0]["display_name"] == display_name


def test_search_returns_username_and_display_name(
    client,
    db_session,
    search_token,
):
    username = f"{search_token}user"
    display_name = "Alice Johnson"

    user = create_user(
        db_session,
        username=username,
        display_name=display_name,
    )

    authenticate_client(client, user)

    response = client.get(
        f"/api/users/search?q={search_token}"
    )

    assert response.status_code == 200

    users = response.json()["users"]

    assert len(users) == 1

    result = users[0]

    assert result["id"] == str(user.id)
    assert result["username"] == username
    assert result["display_name"] == display_name


def test_search_and_batch_include_profile_picture_urls(client, db_session, monkeypatch, search_token):
    user = create_user(db_session, username=f"{search_token}avatar")
    user.profile_picture_key = f"profile-pictures/{user.id}/avatar.png"
    db_session.commit()
    monkeypatch.setattr(
        "app.services.user_service.generate_profile_picture_url",
        lambda key: f"https://images.example/{key}",
    )
    authenticate_client(client, user)

    search_response = client.get(f"/api/users/search?q={search_token}")
    assert search_response.status_code == 200
    assert search_response.json()["users"][0]["profile_picture_url"] == (
        f"https://images.example/{user.profile_picture_key}"
    )

    batch_response = client.post("/api/users/batch", json={"user_ids": [str(user.id)]})
    assert batch_response.status_code == 200
    assert batch_response.json()["users"][0]["profile_picture_url"] == (
        f"https://images.example/{user.profile_picture_key}"
    )


def test_search_supports_users_without_display_name(
    client,
    db_session,
    search_token,
):
    username = f"{search_token}user"

    user = create_user(
        db_session,
        username=username,
        display_name=None,
    )

    authenticate_client(client, user)

    response = client.get(
        f"/api/users/search?q={search_token}"
    )

    assert response.status_code == 200

    users = response.json()["users"]

    assert len(users) == 1

    result = users[0]

    assert result["username"] == username
    assert result["display_name"] is None


def test_search_returns_matching_active_users(
    client,
    db_session,
    search_token,
):
    username1 = f"{search_token}one"
    username2 = f"{search_token}two"
    other_username = f"other{uuid.uuid4().hex[:12]}"

    user1 = create_user(
        db_session,
        username=username1,
    )

    create_user(
        db_session,
        username=username2,
    )

    create_user(
        db_session,
        username=other_username,
    )

    authenticate_client(client, user1)

    response = client.get(
        f"/api/users/search?q={search_token}"
    )

    assert response.status_code == 200

    returned_usernames = [
        user["username"]
        for user in response.json()["users"]
    ]

    assert username1 in returned_usernames
    assert username2 in returned_usernames
    assert other_username not in returned_usernames
    assert len(returned_usernames) == 2


def test_search_is_case_insensitive(
    client,
    db_session,
    search_token,
):
    username = f"{search_token.upper()}User"

    user = create_user(
        db_session,
        username=username,
    )

    authenticate_client(client, user)

    response = client.get(
        f"/api/users/search?q={search_token.lower()}"
    )

    assert response.status_code == 200

    users = response.json()["users"]

    assert len(users) == 1
    assert users[0]["username"] == username


@pytest.mark.parametrize(
    "account_status",
    [
        UserStatus.DISABLED,
        UserStatus.DELETED,
    ],
)
def test_search_excludes_inactive_users(
    client,
    db_session,
    account_status,
    search_token,
):
    active_username = f"{search_token}active"
    inactive_username = f"{search_token}inactive"

    active_user = create_user(
        db_session,
        username=active_username,
    )

    create_user(
        db_session,
        username=inactive_username,
        status=account_status,
    )

    authenticate_client(client, active_user)

    response = client.get(
        f"/api/users/search?q={search_token}"
    )

    assert response.status_code == 200

    returned_usernames = [
        user["username"]
        for user in response.json()["users"]
    ]

    assert active_username in returned_usernames
    assert inactive_username not in returned_usernames


def test_search_respects_result_limit(
    client,
    db_session,
    search_token,
):
    user = create_user(
        db_session,
        username=f"{search_token}one",
    )

    create_user(
        db_session,
        username=f"{search_token}two",
    )

    create_user(
        db_session,
        username=f"{search_token}three",
    )

    authenticate_client(client, user)

    response = client.get(
        f"/api/users/search?q={search_token}&limit=2"
    )

    assert response.status_code == 200
    assert len(response.json()["users"]) == 2


def test_search_rejects_query_shorter_than_two_characters(
    client,
    db_session,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.get("/api/users/search?q=a")

    assert response.status_code == 422


def test_search_rejects_limit_above_maximum(
    client,
    db_session,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.get(
        "/api/users/search?q=ab&limit=21"
    )

    assert response.status_code == 422


def test_search_without_authentication_returns_401(client):
    response = client.get("/api/users/search?q=ab")

    assert response.status_code == 401


# --------------------------------------------------
# Batch user lookup
# --------------------------------------------------


def test_batch_lookup_returns_active_usernames(
    client,
    db_session,
):
    user1 = create_user(db_session)
    user2 = create_user(db_session, display_name="Ada Lovelace")

    authenticate_client(client, user1)

    response = client.post(
        "/api/users/batch",
        json={
            "user_ids": [
                str(user1.id),
                str(user2.id),
            ]
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data["users"]) == 2

    returned_ids = [
        user["id"] for user in data["users"]
    ]

    assert returned_ids == [
        str(user1.id),
        str(user2.id),
    ]

    assert data["users"][0]["username"] == user1.username
    assert data["users"][1]["username"] == user2.username
    assert data["users"][1]["display_name"] == "Ada Lovelace"


@pytest.mark.parametrize(
    "account_status",
    [
        UserStatus.DISABLED,
        UserStatus.DELETED,
    ],
)
def test_batch_lookup_masks_inactive_users(
    client,
    db_session,
    account_status,
):
    active_user = create_user(db_session)

    inactive_user = create_user(
        db_session,
        status=account_status,
    )

    authenticate_client(client, active_user)

    response = client.post(
        "/api/users/batch",
        json={
            "user_ids": [
                str(active_user.id),
                str(inactive_user.id),
            ]
        },
    )

    assert response.status_code == 200

    users = response.json()["users"]

    active_result = users[0]
    inactive_result = users[1]

    assert active_result["id"] == str(active_user.id)
    assert active_result["username"] == active_user.username
    assert active_result["display_name"] == active_user.display_name

    assert inactive_result["id"] == str(inactive_user.id)
    assert inactive_result["display_name"] == "Deleted/Disabled user"
    assert "username" not in inactive_result


def test_batch_lookup_omits_unknown_user_ids(
    client,
    db_session,
):
    user = create_user(db_session)
    unknown_id = uuid.uuid4()

    authenticate_client(client, user)

    response = client.post(
        "/api/users/batch",
        json={
            "user_ids": [
                str(user.id),
                str(unknown_id),
            ]
        },
    )

    assert response.status_code == 200

    users = response.json()["users"]

    assert len(users) == 1
    assert users[0]["id"] == str(user.id)


def test_batch_lookup_removes_duplicate_ids(
    client,
    db_session,
):
    user1 = create_user(db_session)
    user2 = create_user(db_session)

    authenticate_client(client, user1)

    response = client.post(
        "/api/users/batch",
        json={
            "user_ids": [
                str(user1.id),
                str(user2.id),
                str(user1.id),
            ]
        },
    )

    assert response.status_code == 200

    users = response.json()["users"]

    assert len(users) == 2

    assert [
        user["id"] for user in users
    ] == [
        str(user1.id),
        str(user2.id),
    ]


def test_batch_lookup_rejects_empty_user_ids(
    client,
    db_session,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.post(
        "/api/users/batch",
        json={"user_ids": []},
    )

    assert response.status_code == 422


def test_batch_lookup_rejects_more_than_100_ids(
    client,
    db_session,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.post(
        "/api/users/batch",
        json={
            "user_ids": [
                str(uuid.uuid4())
                for _ in range(101)
            ]
        },
    )

    assert response.status_code == 422


def test_batch_lookup_rejects_invalid_uuid(
    client,
    db_session,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.post(
        "/api/users/batch",
        json={
            "user_ids": ["not-a-valid-uuid"]
        },
    )

    assert response.status_code == 422


def test_batch_lookup_without_authentication_returns_401(
    client,
):
    response = client.post(
        "/api/users/batch",
        json={
            "user_ids": [
                str(uuid.uuid4())
            ]
        },
    )

    assert response.status_code == 401
