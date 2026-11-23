
import logging
import uuid
from datetime import UTC, datetime
from uuid import UUID

from common.events import build_event
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.outbox import OutboxEvent
from app.models.user import User, UserStatus
from app.schemas.user import (
    UserBatchRequest,
    UserBatchResult,
    UserProfileUpdateRequest,
    UserRegisterRequest,
    UserSearchResult,
)
from app.services.storage_service import (
    StorageOperationError,
    delete_profile_picture,
    generate_profile_picture_url,
    upload_profile_picture,
)

logger = logging.getLogger(__name__)


class UserNotFoundError(Exception):
    pass


class UserNotActiveError(Exception):
    pass


class UserAlreadyExistsError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def register_user(db: Session, data: UserRegisterRequest) -> User:
    """Register a user and create its outbox event atomically."""

    normalized_username = data.username.lower()
    normalized_email = str(data.email).lower()

    existing_username = db.scalar(
        select(User.id).where(
            func.lower(User.username) == normalized_username
        )
    )

    if existing_username:
        raise UserAlreadyExistsError(
            "USERNAME_TAKEN",
            "Username is already registered",
        )

    existing_email = db.scalar(
        select(User.id).where(User.email == normalized_email)
    )

    if existing_email:
        raise UserAlreadyExistsError(
            "EMAIL_TAKEN",
            "Email is already registered",
        )

    user = User(
        username=data.username,
        email=normalized_email,
        display_name=data.display_name,
        password_hash=hash_password(data.password),
        status=UserStatus.ACTIVE,
    )

    try:
        db.add(user)
        db.flush()

        event_id = uuid.uuid4()
        occurred_at = datetime.now(UTC)

        event_payload = {
            "event_id": str(event_id),
            "type": "user.registered",
            "version": 1,
            "occurred_at": occurred_at.isoformat(),
            "payload": {
                "user_id": str(user.id),
                "username": user.username,
                "email": user.email,
                "display_name": user.display_name,
            },
            "meta": {
                "request_id": None,
            },
        }

        outbox_event = OutboxEvent(
            event_id=event_id,
            type="user.registered",
            payload=event_payload,
        )

        db.add(outbox_event)

        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()

        existing_username = db.scalar(
            select(User.id).where(
                func.lower(User.username) == normalized_username
            )
        )

        if existing_username:
            raise UserAlreadyExistsError(
                "USERNAME_TAKEN",
                "Username is already registered",
            ) from None

        existing_email = db.scalar(
            select(User.id).where(User.email == normalized_email)
        )

        if existing_email:
            raise UserAlreadyExistsError(
                "EMAIL_TAKEN",
                "Email is already registered",
            ) from None

        raise

    except Exception:
        db.rollback()
        raise

    return user


def get_user_profile(db: Session, user_id: UUID) -> User:
    """Retrieve the authenticated user's active profile."""

    user = db.scalar(
        select(User).where(User.id == user_id)
    )

    if user is None:
        raise UserNotFoundError()

    if user.status != UserStatus.ACTIVE:
        raise UserNotActiveError()

    return user


def update_user_profile(
    db: Session,
    user_id: UUID,
    data: UserProfileUpdateRequest,
    request_id: str | None = None,
) -> User:
    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )

    if user is None:
        raise UserNotFoundError()

    if user.status != UserStatus.ACTIVE:
        raise UserNotActiveError()

    try:
        changed = False

        for field in ("display_name", "bio", "job_title"):
            if field not in data.model_fields_set:
                continue

            new_value = getattr(data, field)

            if getattr(user, field) != new_value:
                setattr(user, field, new_value)
                changed = True

        if not changed:
            return user

        db.flush()

        event = build_event(
            type="user.updated",
            payload={
                "user_id": str(user.id),
                "username": user.username,
                "email": user.email,
                "display_name": user.display_name,
                "bio": user.bio,
                "job_title": user.job_title,
                "profile_picture_key": user.profile_picture_key,
                "status": user.status.value,
            },
            request_id=request_id,
        )

        outbox_event = OutboxEvent(
            event_id=event.event_id,
            type=event.type,
            payload=event.model_dump(mode="json"),
        )

        db.add(outbox_event)
        db.commit()
        db.refresh(user)

        return user

    except Exception:
        db.rollback()
        raise


def upload_user_profile_picture(
    db: Session,
    user_id: UUID,
    object_key: str,
    file_content: bytes,
    content_type: str,
    request_id: str | None = None,
) -> User:
    """Upload a profile picture and update the user and outbox atomically."""

    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )

    if user is None:
        raise UserNotFoundError()

    if user.status != UserStatus.ACTIVE:
        raise UserNotActiveError()

    old_object_key = user.profile_picture_key

    uploaded = False
    committed = False

    try:
        upload_profile_picture(
            object_key,
            file_content,
            content_type,
        )
        uploaded = True

        user.profile_picture_key = object_key
        db.flush()

        event = build_event(
            type="user.updated",
            payload={
                "user_id": str(user.id),
                "username": user.username,
                "email": user.email,
                "display_name": user.display_name,
                "bio": user.bio,
                "job_title": user.job_title,
                "profile_picture_key": user.profile_picture_key,
                "status": user.status.value,
            },
            request_id=request_id,
        )

        outbox_event = OutboxEvent(
            event_id=event.event_id,
            type=event.type,
            payload=event.model_dump(mode="json"),
        )

        db.add(outbox_event)
        db.commit()
        committed = True
        db.refresh(user)

    except Exception:
        db.rollback()

        if uploaded and not committed:
            try:
                delete_profile_picture(object_key)
            except StorageOperationError:
                logger.exception(
                    "Failed to clean up newly uploaded profile picture: %s",
                    object_key,
                )

        raise

    if old_object_key and old_object_key != object_key:
        try:
            delete_profile_picture(old_object_key)
        except StorageOperationError:
            logger.exception(
                "Failed to delete previous profile picture: %s",
                old_object_key,
            )

    return user


def delete_user_profile_picture(
    db: Session,
    user_id: UUID,
    request_id: str | None = None,
) -> User:
    """Remove the user's profile picture and create an outbox event."""

    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )

    if user is None:
        raise UserNotFoundError()

    if user.status != UserStatus.ACTIVE:
        raise UserNotActiveError()

    old_object_key = user.profile_picture_key

    if old_object_key is None:
        return user

    try:
        user.profile_picture_key = None
        db.flush()

        event = build_event(
            type="user.updated",
            payload={
                "user_id": str(user.id),
                "username": user.username,
                "email": user.email,
                "display_name": user.display_name,
                "bio": user.bio,
                "job_title": user.job_title,
                "profile_picture_key": None,
                "status": user.status.value,
            },
            request_id=request_id,
        )

        outbox_event = OutboxEvent(
            event_id=event.event_id,
            type=event.type,
            payload=event.model_dump(mode="json"),
        )

        db.add(outbox_event)
        db.commit()
        db.refresh(user)

    except Exception:
        db.rollback()
        raise

    try:
        delete_profile_picture(old_object_key)
    except StorageOperationError:
        logger.exception(
            "Failed to delete removed profile picture from S3: %s",
            old_object_key,
        )

    return user


def delete_user_account(
    db: Session,
    user_id: UUID,
    request_id: str | None = None,
) -> None:
    """Soft-delete an account and create its outbox event atomically."""

    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )

    if user is None:
        raise UserNotFoundError()

    if user.status != UserStatus.ACTIVE:
        raise UserNotActiveError()

    try:
        user.status = UserStatus.DELETED
        user.deleted_at = datetime.now(UTC)
        user.email = None
        user.display_name = None
        user.username = f"deleted-{user.id}"

        db.flush()

        event = build_event(
            type="user.deleted",
            payload={"user_id": str(user.id)},
            request_id=request_id,
        )

        db.add(
            OutboxEvent(
                event_id=event.event_id,
                type=event.type,
                payload=event.model_dump(mode="json"),
            )
        )

        db.commit()

    except Exception:
        db.rollback()
        raise


def search_users(
    db: Session,
    query: str,
    limit: int = 10,
) -> list[UserSearchResult]:
    """Search active users by username or display-name prefix."""

    normalized_query = query.strip().lower()

    if len(normalized_query) < 2:
        return []

    escaped_query = (
        normalized_query
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )

    search_pattern = f"{escaped_query}%"

    users = db.scalars(
        select(User)
        .where(
            User.status == UserStatus.ACTIVE,
            or_(
                func.lower(User.username).like(
                    search_pattern,
                    escape="\\",
                ),
                User.display_name.ilike(
                    search_pattern,
                    escape="\\",
                ),
            ),
        )
        .order_by(func.lower(User.username))
        .limit(limit)
    ).all()

    return [
        UserSearchResult(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            profile_picture_url=(
                generate_profile_picture_url(user.profile_picture_key)
                if user.profile_picture_key else None
            ),
        )
        for user in users
    ]


def get_users_by_ids(
    db: Session,
    data: UserBatchRequest,
) -> list[UserBatchResult]:
    """Retrieve multiple users while masking inactive accounts."""

    unique_ids = list(dict.fromkeys(data.user_ids))

    users = db.scalars(
        select(User).where(User.id.in_(unique_ids))
    ).all()

    users_by_id = {user.id: user for user in users}

    results = []

    for user_id in unique_ids:
        user = users_by_id.get(user_id)

        if user is None:
            continue

        if user.status == UserStatus.ACTIVE:
            results.append(
                UserBatchResult(
                    id=user.id,
                    username=user.username,
                    display_name=user.display_name,
                    profile_picture_url=(
                        generate_profile_picture_url(user.profile_picture_key)
                        if user.profile_picture_key else None
                    ),
                )
            )
        else:
            results.append(
                UserBatchResult(
                    id=user.id,
                    display_name="Deleted/Disabled user",
                )
            )

    return results
