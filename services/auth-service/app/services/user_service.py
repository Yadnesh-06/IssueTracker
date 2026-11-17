import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.outbox import OutboxEvent
from app.models.user import User, UserStatus
from app.schemas.user import UserRegisterRequest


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
        occurred_at = datetime.now(timezone.utc)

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
