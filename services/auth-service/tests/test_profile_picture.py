import uuid
from io import BytesIO

import pytest
from app.api import users as users_api
from app.main import app
from app.models.outbox import OutboxEvent
from app.models.user import User, UserStatus
from app.services import user_service
from app.services.storage_service import StorageOperationError
from common.auth import CurrentUser, get_current_user
from PIL import Image
from sqlalchemy import func, select


def create_user(db_session, status=UserStatus.ACTIVE, picture_key=None):
    suffix = uuid.uuid4().hex[:10]

    user = User(
        username=f"picture{suffix}",
        email=f"picture{suffix}@example.com",
        display_name="Picture User",
        password_hash="test-password-hash",
        status=status,
        profile_picture_key=picture_key,
    )

    db_session.add(user)
    db_session.flush()

    return user


def authenticate_client(client, user):
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=user.id,
        username=user.username,
    )


def create_image(image_format="JPEG"):
    image = Image.new("RGB", (100, 100), color="red")
    image_bytes = BytesIO()
    image.save(image_bytes, format=image_format)
    return image_bytes.getvalue()


def outbox_count(db_session):
    return db_session.scalar(
        select(func.count()).select_from(OutboxEvent)
    )


# --------------------------------------------------
# Upload profile picture
# --------------------------------------------------

def test_upload_profile_picture(client, db_session, monkeypatch):
    user = create_user(db_session)
    authenticate_client(client, user)

    uploaded_objects = []

    def mock_upload(object_key, file_content, content_type):
        uploaded_objects.append(
            (object_key, file_content, content_type)
        )

    monkeypatch.setattr(
        user_service,
        "upload_profile_picture",
        mock_upload,
    )
    monkeypatch.setattr(
        users_api,
        "generate_profile_picture_url",
        lambda key: f"https://example.com/{key}",
    )

    response = client.put(
        "/api/users/me/profile-picture",
        files={
            "file": (
                "profile.jpg",
                create_image("JPEG"),
                "image/jpeg",
            )
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["profile_picture_url"].startswith(
        "https://example.com/profile-pictures/"
    )
    assert len(uploaded_objects) == 1
    assert uploaded_objects[0][2] == "image/jpeg"

    updated_user = db_session.get(User, user.id)

    assert updated_user.profile_picture_key is not None
    assert updated_user.profile_picture_key.startswith(
        f"profile-pictures/{user.id}/"
    )

    event = db_session.execute(
        select(OutboxEvent).where(
            OutboxEvent.type == "user.updated",
            OutboxEvent.payload["payload"]["user_id"].as_string() == str(user.id),
        )
    ).scalar_one()

    assert event is not None
    assert (
        event.payload["payload"]["profile_picture_key"]
        == updated_user.profile_picture_key
    )


def test_upload_replaces_existing_picture(
    client,
    db_session,
    monkeypatch,
):
    old_key = "profile-pictures/old-picture.jpg"

    user = create_user(
        db_session,
        picture_key=old_key,
    )
    authenticate_client(client, user)

    deleted_keys = []

    monkeypatch.setattr(
        user_service,
        "upload_profile_picture",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        user_service,
        "delete_profile_picture",
        lambda key: deleted_keys.append(key),
    )
    monkeypatch.setattr(
        users_api,
        "generate_profile_picture_url",
        lambda key: f"https://example.com/{key}",
    )

    response = client.put(
        "/api/users/me/profile-picture",
        files={
            "file": (
                "new-profile.png",
                create_image("PNG"),
                "image/png",
            )
        },
    )

    assert response.status_code == 200
    assert response.json()["profile_picture_url"] is not None

    updated_user = db_session.get(User, user.id)

    assert updated_user.profile_picture_key != old_key
    assert updated_user.profile_picture_key.endswith(".png")
    assert deleted_keys == [old_key]


def test_upload_invalid_image_returns_422(
    client,
    db_session,
    monkeypatch,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    upload_called = False

    def mock_upload(*args, **kwargs):
        nonlocal upload_called
        upload_called = True

    monkeypatch.setattr(
        user_service,
        "upload_profile_picture",
        mock_upload,
    )

    response = client.put(
        "/api/users/me/profile-picture",
        files={
            "file": (
                "invalid.jpg",
                b"this is not an image",
                "image/jpeg",
            )
        },
    )

    assert response.status_code == 422
    assert (
        response.json()["detail"]["code"]
        == "INVALID_PROFILE_PICTURE"
    )
    assert upload_called is False


def test_upload_oversized_image_returns_422(
    client,
    db_session,
    monkeypatch,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    upload_called = False

    def mock_upload(*args, **kwargs):
        nonlocal upload_called
        upload_called = True

    monkeypatch.setattr(
        user_service,
        "upload_profile_picture",
        mock_upload,
    )

    response = client.put(
        "/api/users/me/profile-picture",
        files={
            "file": (
                "large.jpg",
                b"x" * (2 * 1024 * 1024 + 1),
                "image/jpeg",
            )
        },
    )

    assert response.status_code == 422
    assert upload_called is False


def test_upload_without_authentication_returns_401(client):
    response = client.put(
        "/api/users/me/profile-picture",
        files={
            "file": (
                "profile.jpg",
                create_image("JPEG"),
                "image/jpeg",
            )
        },
    )

    assert response.status_code == 401


def test_upload_storage_failure_returns_503(
    client,
    db_session,
    monkeypatch,
):
    user = create_user(db_session)

    # Release the test session's savepoint so the service rollback
    # does not remove the test user created above.
    db_session.commit()

    authenticate_client(client, user)

    def mock_upload(*args, **kwargs):
        raise StorageOperationError("S3 upload failed")

    monkeypatch.setattr(
        user_service,
        "upload_profile_picture",
        mock_upload,
    )

    initial_count = outbox_count(db_session)

    response = client.put(
        "/api/users/me/profile-picture",
        files={
            "file": (
                "profile.jpg",
                create_image("JPEG"),
                "image/jpeg",
            )
        },
    )

    assert response.status_code == 503

    updated_user = db_session.get(User, user.id)

    assert updated_user.profile_picture_key is None
    assert outbox_count(db_session) == initial_count


# --------------------------------------------------
# Delete profile picture
# --------------------------------------------------

def test_delete_profile_picture(client, db_session, monkeypatch):
    old_key = "profile-pictures/existing-picture.jpg"

    user = create_user(
        db_session,
        picture_key=old_key,
    )
    authenticate_client(client, user)

    deleted_keys = []

    monkeypatch.setattr(
        user_service,
        "delete_profile_picture",
        lambda key: deleted_keys.append(key),
    )

    response = client.delete(
        "/api/users/me/profile-picture"
    )

    assert response.status_code == 200
    assert response.json()["profile_picture_url"] is None

    updated_user = db_session.get(User, user.id)

    assert updated_user.profile_picture_key is None
    assert deleted_keys == [old_key]

    event = db_session.execute(
        select(OutboxEvent).where(
            OutboxEvent.type == "user.updated",
            OutboxEvent.payload["payload"]["user_id"].as_string() == str(user.id),
        )
    ).scalar_one()

    assert event is not None
    assert event.payload["payload"]["profile_picture_key"] is None


def test_delete_when_picture_does_not_exist_is_noop(
    client,
    db_session,
    monkeypatch,
):
    user = create_user(db_session)
    authenticate_client(client, user)

    initial_count = outbox_count(db_session)

    deleted_keys = []

    monkeypatch.setattr(
        user_service,
        "delete_profile_picture",
        lambda key: deleted_keys.append(key),
    )

    response = client.delete(
        "/api/users/me/profile-picture"
    )

    assert response.status_code == 200
    assert response.json()["profile_picture_url"] is None

    assert deleted_keys == []
    assert outbox_count(db_session) == initial_count


def test_delete_without_authentication_returns_401(client):
    response = client.delete(
        "/api/users/me/profile-picture"
    )

    assert response.status_code == 401

def test_database_failure_cleans_up_uploaded_picture(
    db_session,
    monkeypatch,
):
    user = create_user(db_session)

    # Preserve the test user when the service rolls back.
    db_session.commit()

    uploaded_keys = []
    deleted_keys = []

    def mock_upload(object_key, file_content, content_type):
        uploaded_keys.append(object_key)

    def mock_delete(object_key):
        deleted_keys.append(object_key)

    def mock_build_event(*args, **kwargs):
        raise RuntimeError("Simulated database operation failure")

    monkeypatch.setattr(
        user_service,
        "upload_profile_picture",
        mock_upload,
    )
    monkeypatch.setattr(
        user_service,
        "delete_profile_picture",
        mock_delete,
    )
    monkeypatch.setattr(
        user_service,
        "build_event",
        mock_build_event,
    )

    object_key = f"profile-pictures/{user.id}/test.jpg"

    with pytest.raises(
        RuntimeError,
        match="Simulated database operation failure",
    ):
        user_service.upload_user_profile_picture(
            db=db_session,
            user_id=user.id,
            object_key=object_key,
            file_content=create_image("JPEG"),
            content_type="image/jpeg",
        )

    assert uploaded_keys == [object_key]
    assert deleted_keys == [object_key]

    updated_user = db_session.get(User, user.id)
    assert updated_user.profile_picture_key is None
