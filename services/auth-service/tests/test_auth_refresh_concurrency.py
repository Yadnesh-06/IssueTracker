"""Integration tests for concurrent refresh-token rotation."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.core.security import (
    InvalidRefreshTokenError,
    create_refresh_token,
)
from app.database import SessionLocal
from app.models.refresh_session import RefreshSession
from app.models.user import User, UserStatus
from app.services.auth_service import refresh_users_session
from app.services.refresh_session_service import (
    create_refresh_session,
    hash_refresh_token,
)
from sqlalchemy import func, select


def test_concurrent_refresh_allows_only_one_rotation():
    """Only one transaction can consume a refresh token."""

    user_id = uuid.uuid4()
    username = f"concurrent_{uuid.uuid4().hex[:12]}"
    refresh_token = create_refresh_token(
        user_id=user_id,
        username=username,
    )

    # Create committed records visible to both connections.
    with SessionLocal() as db:
        user = User(
            id=user_id,
            username=username,
            email=f"{username}@example.com",
            password_hash="not-used-in-this-test",
            status=UserStatus.ACTIVE,
        )

        try:
            db.add(user)
            db.flush()

            create_refresh_session(
                db,
                user_id=user_id,
                token=refresh_token,
            )

            db.commit()
        except Exception:
            db.rollback()
            raise

    barrier = Barrier(2)

    def attempt_refresh():
        # Each worker owns its own database session.
        with SessionLocal() as db:
            barrier.wait(timeout=10)

            try:
                refresh_users_session(db, refresh_token)
                return "success"
            except InvalidRefreshTokenError:
                return "rejected"

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(attempt_refresh) for _ in range(2)]
            results = [future.result(timeout=20) for future in futures]

        assert sorted(results) == [
            "rejected",
            "success",
        ]

        # Confirm exactly one replacement session was created.
        with SessionLocal() as db:
            original = db.scalar(
                select(RefreshSession).where(
                    RefreshSession.token_hash == hash_refresh_token(refresh_token)
                )
            )

            assert original is not None
            assert original.used_at is not None
            assert original.replaced_by_id is not None

            replacement_count = db.scalar(
                select(func.count())
                .select_from(RefreshSession)
                .where(RefreshSession.user_id == user_id)
            )

            # Original session + exactly one replacement.
            assert replacement_count == 2

            replacement = db.get(
                RefreshSession,
                original.replaced_by_id,
            )
            assert replacement is not None

    finally:
        # User deletion cascades to its refresh sessions.
        with SessionLocal() as db:
            try:
                user = db.get(User, user_id)

                if user is not None:
                    db.delete(user)

                db.commit()
            except Exception:
                db.rollback()
                raise
