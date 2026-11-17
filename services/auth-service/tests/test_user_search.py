
import uuid

import pytest
from app.main import app
from app.models.user import User, UserStatus
from common.auth import CurrentUser, get_current_user


def create_user(
    db_session,
    username=None,
    display_name="Test User",
    status=UserStatus.ACTIVE,
):
    suffix = uuid.uuid4().hex[:10]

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


def test_search_matches_display_name(client, db_session):
    user = create_user(
        db_session,
        username="patil123",
        display_name="Yadnesh Patil",
    )

    authenticate_client(client, user)

    response = client.get("/api/users/search?q=yad")

    assert response.status_code == 200

    users = response.json()["users"]

    assert len(users) == 1
    assert users[0]["username"] == "patil123"
    assert users[0]["display_name"] == "Yadnesh Patil"


def test_search_display_name_is_case_insensitive(
    client,
    db_session,
):
    user = create_user(
        db_session,
        username="patil123",
        display_name="Yadnesh Patil",
    )

    authenticate_client(client, user)

    response = client.get("/api/users/search?q=YAD")

    assert response.status_code == 200

    users = response.json()["users"]

    assert len(users) == 1
    assert users[0]["display_name"] == "Yadnesh Patil"


def test_search_returns_username_and_display_name(
    client,
    db_session,
):
    user = create_user(
        db_session,
        username="yadnesh123",
        display_name="Yadnesh Patil",
    )

    authenticate_client(client, user)

    response = client.get("/api/users/search?q=yad")

    assert response.status_code == 200

    result = response.json()["users"][0]

    assert result["id"] == str(user.id)
    assert result["username"] == "yadnesh123"
    assert result["display_name"] == "Yadnesh Patil"


def test_search_supports_users_without_display_name(
    client,
    db_session,
):
    user = create_user(
        db_session,
        username="yadnesh123",
        display_name=None,
    )

    authenticate_client(client, user)

    response = client.get("/api/users/search?q=yad")

    assert response.status_code == 200

    result = response.json()["users"][0]

    assert result["username"] == "yadnesh123"
    assert result["display_name"] is None


def test_search_returns_matching_active_users(client, db_session):
    user1 = create_user(db_session, username="yadnesh")
    user2 = create_user(db_session, username="yadnesh_dev")
    create_user(db_session, username="vishwanth")

    authenticate_client(client, user1)

    response = client.get("/api/users/search?q=yad")

    assert response.status_code == 200

    data = response.json()

    returned_usernames = [
        user["username"] for user in data["users"]
    ]

    assert "yadnesh" in returned_usernames
    assert "yadnesh_dev" in returned_usernames
    assert "vishwanth" not in returned_usernames


def test_search_is_case_insensitive(client, db_session):
    user = create_user(db_session, username="Yadnesh")
    authenticate_client(client, user)

    response = client.get("/api/users/search?q=yad")

    assert response.status_code == 200
    assert len(response.json()["users"]) == 1
    assert response.json()["users"][0]["username"] == "Yadnesh"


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
):
    active_user = create_user(
        db_session,
        username="searchactive",
    )

    create_user(
        db_session,
        username="searchinactive",
        status=account_status,
    )

    authenticate_client(client, active_user)

    response = client.get("/api/users/search?q=search")

    assert response.status_code == 200

    returned_usernames = [
        user["username"]
        for user in response.json()["users"]
    ]

    assert "searchactive" in returned_usernames
    assert "searchinactive" not in returned_usernames


def test_search_respects_result_limit(client, db_session):
    user = create_user(db_session, username="limituser1")

    create_user(db_session, username="limituser2")
    create_user(db_session, username="limituser3")

    authenticate_client(client, user)

    response = client.get(
        "/api/users/search?q=limit&limit=2"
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


def test_search_rejects_limit_above_maximum(client, db_session):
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

def test_batch_lookup_returns_active_usernames(client, db_session):
    user1 = create_user(db_session)
    user2 = create_user(db_session)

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
    assert "display_name" not in active_result

    assert inactive_result["id"] == str(inactive_user.id)
    assert inactive_result["display_name"] == "Deleted/Disabled user"
    assert "username" not in inactive_result


def test_batch_lookup_omits_unknown_user_ids(client, db_session):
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


def test_batch_lookup_removes_duplicate_ids(client, db_session):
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


def test_batch_lookup_rejects_empty_user_ids(client, db_session):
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


def test_batch_lookup_rejects_invalid_uuid(client, db_session):
    user = create_user(db_session)
    authenticate_client(client, user)

    response = client.post(
        "/api/users/batch",
        json={
            "user_ids": ["not-a-valid-uuid"]
        },
    )

    assert response.status_code == 422


def test_batch_lookup_without_authentication_returns_401(client):
    response = client.post(
        "/api/users/batch",
        json={"user_ids": [str(uuid.uuid4())]},
    )

    assert response.status_code == 401
