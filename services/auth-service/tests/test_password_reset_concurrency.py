"""Integration tests for concurrent password-reset operations."""

import hashlib
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from app.core.security import (
    InvalidRefreshTokenError,
    hash_password,
    verify_password,
)
from app.database import SessionLocal, engine
from app.models.password_reset import PasswordResetToken
from app.models.refresh_session import RefreshSession
from app.models.user import User, UserStatus
from app.schemas.auth_schema import LoginRequest, ResetPasswordRequest
from app.services.auth_service import (
    InvalidCredentialsError,
    login_user,
    refresh_users_session,
)
from app.services.password_reset_service import (
    InvalidPasswordResetTokenError,
    reset_password,
)
from sqlalchemy import select

OLD_PASSWORD = "OldSecurePassword123"
NEW_PASSWORD = "NewSecurePassword456"
OTHER_PASSWORD = "OtherSecurePassword789"


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@pytest.fixture
def reset_account():
    """Create committed records visible to independent sessions."""

    assert engine.url.database == "auth_test_db"

    user_id = uuid.uuid4()
    username = f"reset_concurrent_{uuid.uuid4().hex[:12]}"
    email = f"{username}@example.com"

    tokens = [
        secrets.token_urlsafe(32),
        secrets.token_urlsafe(32),
    ]

    try:
        with SessionLocal() as db:
            user = User(
                id=user_id,
                username=username,
                email=email,
                password_hash=hash_password(OLD_PASSWORD),
                status=UserStatus.ACTIVE,
            )

            db.add(user)
            db.flush()

            for token in tokens:
                db.add(
                    PasswordResetToken(
                        user_id=user_id,
                        token_hash=hash_token(token),
                        expires_at=datetime.now(UTC) + timedelta(minutes=30),
                    )
                )

            db.commit()

        yield {
            "user_id": user_id,
            "email": email,
            "tokens": tokens,
        }

    finally:
        # Delete the test account and its dependent records.
        with SessionLocal() as db:
            user = db.get(User, user_id)

            if user is not None:
                db.delete(user)

            db.commit()


def attempt_reset(token, password, barrier):
    """Run a reset using an independent database session."""

    with SessionLocal() as db:
        barrier.wait(timeout=10)

        try:
            reset_password(
                db,
                ResetPasswordRequest(
                    token=token,
                    new_password=password,
                ),
            )

            return "success", password

        except InvalidPasswordResetTokenError:
            return "rejected", password


@pytest.mark.parametrize(
    "use_same_token",
    [True, False],
    ids=["same-token", "different-tokens"],
)
def test_concurrent_password_resets_allow_only_one_success(
    reset_account,
    use_same_token,
):
    first_token, second_token = reset_account["tokens"]

    if use_same_token:
        second_token = first_token

    barrier = Barrier(2)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(
                attempt_reset,
                first_token,
                NEW_PASSWORD,
                barrier,
            ),
            executor.submit(
                attempt_reset,
                second_token,
                OTHER_PASSWORD,
                barrier,
            ),
        ]

        results = [future.result(timeout=20) for future in futures]

    assert sorted(result[0] for result in results) == [
        "rejected",
        "success",
    ]

    winning_password = next(
        password for result, password in results if result == "success"
    )

    with SessionLocal() as db:
        user = db.get(User, reset_account["user_id"])

        assert user is not None
        assert user.token_version == 1

        assert verify_password(
            winning_password,
            user.password_hash,
        )

        assert not verify_password(
            OLD_PASSWORD,
            user.password_hash,
        )

        records = db.scalars(
            select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
        ).all()

        assert len(records) == 2
        assert all(record.used_at is not None for record in records)


def test_concurrent_login_and_password_reset(
    reset_account,
):
    barrier = Barrier(2)

    def attempt_login():
        with SessionLocal() as db:
            barrier.wait(timeout=10)

            try:
                tokens = login_user(
                    db,
                    LoginRequest(
                        email=reset_account["email"],
                        password=OLD_PASSWORD,
                    ),
                )

                return tokens.refresh_token

            except InvalidCredentialsError:
                return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        login_future = executor.submit(attempt_login)

        reset_future = executor.submit(
            attempt_reset,
            reset_account["tokens"][0],
            NEW_PASSWORD,
            barrier,
        )

        old_refresh_token = login_future.result(timeout=20)
        reset_result = reset_future.result(timeout=20)

    assert reset_result[0] == "success"

    # If login completed before the reset, its refresh token
    # must nevertheless be invalid after the reset commits.
    if old_refresh_token is not None:
        with SessionLocal() as db, pytest.raises(InvalidRefreshTokenError):
            refresh_users_session(
                db,
                old_refresh_token,
            )

    with SessionLocal() as db, pytest.raises(InvalidCredentialsError):
        login_user(
            db,
            LoginRequest(
                email=reset_account["email"],
                password=OLD_PASSWORD,
            ),
        )

    with SessionLocal() as db:
        tokens = login_user(
            db,
            LoginRequest(
                email=reset_account["email"],
                password=NEW_PASSWORD,
            ),
        )

        assert tokens.access_token
        assert tokens.refresh_token

        refreshed = refresh_users_session(
            db,
            tokens.refresh_token,
        )

        assert refreshed.access_token


def test_concurrent_refresh_and_password_reset(
    reset_account,
):
    with SessionLocal() as db:
        tokens = login_user(
            db,
            LoginRequest(
                email=reset_account["email"],
                password=OLD_PASSWORD,
            ),
        )

        original_refresh_token = tokens.refresh_token

    barrier = Barrier(2)

    def attempt_refresh():
        with SessionLocal() as db:
            barrier.wait(timeout=10)

            try:
                refreshed = refresh_users_session(
                    db,
                    original_refresh_token,
                )

                return refreshed.refresh_token

            except InvalidRefreshTokenError:
                return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        refresh_future = executor.submit(attempt_refresh)

        reset_future = executor.submit(
            attempt_reset,
            reset_account["tokens"][0],
            NEW_PASSWORD,
            barrier,
        )

        rotated_token = refresh_future.result(timeout=20)
        reset_result = reset_future.result(timeout=20)

    assert reset_result[0] == "success"

    tokens_to_check = [original_refresh_token]

    if rotated_token is not None:
        tokens_to_check.append(rotated_token)

    for token in tokens_to_check:
        with SessionLocal() as db, pytest.raises(InvalidRefreshTokenError):
            refresh_users_session(db, token)

    with SessionLocal() as db:
        active_sessions = db.scalars(
            select(RefreshSession).where(
                RefreshSession.user_id == reset_account["user_id"],
                RefreshSession.used_at.is_(None),
                RefreshSession.revoked_at.is_(None),
            )
        ).all()

        assert active_sessions == []


def test_password_reset_revokes_multiple_refresh_sessions(
    reset_account,
):
    refresh_tokens = []

    for _ in range(3):
        with SessionLocal() as db:
            tokens = login_user(
                db,
                LoginRequest(
                    email=reset_account["email"],
                    password=OLD_PASSWORD,
                ),
            )

            refresh_tokens.append(tokens.refresh_token)

    assert len(set(refresh_tokens)) == 3

    with SessionLocal() as db:
        reset_password(
            db,
            ResetPasswordRequest(
                token=reset_account["tokens"][0],
                new_password=NEW_PASSWORD,
            ),
        )

    for token in refresh_tokens:
        with SessionLocal() as db, pytest.raises(InvalidRefreshTokenError):
            refresh_users_session(db, token)

    with SessionLocal() as db:
        records = db.scalars(
            select(RefreshSession).where(
                RefreshSession.user_id == reset_account["user_id"]
            )
        ).all()

        assert len(records) == 3

        assert all(record.revoked_at is not None for record in records)


def test_password_reset_commit_failure_rolls_back_all_changes(
    reset_account, monkeypatch
):
    from sqlalchemy.exc import SQLAlchemyError

    with SessionLocal() as db:
        tokens = login_user(
            db,
            LoginRequest(
                email=reset_account["email"],
                password=OLD_PASSWORD,
            ),
        )

        old_refresh_token = tokens.refresh_token

    with SessionLocal() as db:

        def fail_commit():
            db.flush()
            raise SQLAlchemyError("Simulated commit failure")

        monkeypatch.setattr(db, "commit", fail_commit)

        with pytest.raises(SQLAlchemyError):
            reset_password(
                db,
                ResetPasswordRequest(
                    token=reset_account["tokens"][0],
                    new_password=NEW_PASSWORD,
                ),
            )

    # Verify persisted state using a separate connection.
    with SessionLocal() as db:
        user = db.get(User, reset_account["user_id"])

        assert user is not None
        assert user.token_version == 0

        assert verify_password(
            OLD_PASSWORD,
            user.password_hash,
        )

        assert not verify_password(
            NEW_PASSWORD,
            user.password_hash,
        )

        reset_records = db.scalars(
            select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
        ).all()

        assert len(reset_records) == 2

        assert all(record.used_at is None for record in reset_records)

        refresh_records = db.scalars(
            select(RefreshSession).where(RefreshSession.user_id == user.id)
        ).all()

        assert len(refresh_records) == 1
        assert refresh_records[0].revoked_at is None

        refreshed = refresh_users_session(
            db,
            old_refresh_token,
        )

        assert refreshed.access_token


def test_reset_token_rejected_at_exact_expiry(reset_account, monkeypatch):
    expiry = datetime.now(UTC)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return expiry if tz is not None else expiry.replace(tzinfo=None)

    token = reset_account["tokens"][0]

    with SessionLocal() as db:
        record = db.scalar(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == hash_token(token)
            )
        )

        assert record is not None

        record.expires_at = expiry
        db.commit()

    monkeypatch.setattr(
        "app.services.password_reset_service.datetime",
        FrozenDateTime,
    )

    with SessionLocal() as db, pytest.raises(InvalidPasswordResetTokenError):
        reset_password(
            db,
            ResetPasswordRequest(
                token=token,
                new_password=NEW_PASSWORD,
            ),
        )

    with SessionLocal() as db:
        user = db.get(User, reset_account["user_id"])

        assert user.token_version == 0

        assert verify_password(
            OLD_PASSWORD,
            user.password_hash,
        )

        record = db.scalar(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == hash_token(token)
            )
        )

        assert record.used_at is None


def test_reset_token_visible_to_independent_session_before_email(
    reset_account,
    monkeypatch,
):
    from urllib.parse import parse_qs, urlparse

    from app.schemas.auth_schema import ForgotPasswordRequest
    from app.services.password_reset_service import (
        request_password_reset,
    )

    captured = {}

    monkeypatch.setattr(
        "app.services.password_reset_service.is_email_verified",
        lambda email: True,
    )

    def fake_send_email(recipient, reset_url):
        token = parse_qs(urlparse(reset_url).query)["token"][0]

        # This session is independent of the issuing transaction.
        with SessionLocal() as verification_db:
            record = verification_db.scalar(
                select(PasswordResetToken).where(
                    PasswordResetToken.token_hash == hash_token(token)
                )
            )

            assert record is not None
            assert record.used_at is None

            assert record.user_id == reset_account["user_id"]

        captured["recipient"] = recipient

    monkeypatch.setattr(
        "app.services.password_reset_service.send_password_reset_email",
        fake_send_email,
    )

    with SessionLocal() as db:
        request_password_reset(
            db,
            ForgotPasswordRequest(email=reset_account["email"]),
        )

    assert captured["recipient"] == reset_account["email"]
