import uuid
from datetime import UTC, datetime
from uuid import UUID

from common.events import build_event
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.outbox import OutboxEvent
from app.models.user import User, UserStatus
from app.schemas.user import (
    UserProfileUpdateRequest,
    UserRegisterRequest,
)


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
        # Insert the user first so its generated UUID is available.
        db.add(user)
        db.flush()

        # Generate the registration event.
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

        # Both records are committed in the same transaction.
        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()

        # Handle concurrent duplicate registration requests.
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
        # Never leave a partially completed transaction.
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

    if user.display_name == data.display_name:
        return user

    try:
        user.display_name = data.display_name
        db.flush()

        event = build_event(
            type="user.updated",
            payload={
                "user_id": str(user.id),
                "username": user.username,
                "display_name": user.display_name,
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
