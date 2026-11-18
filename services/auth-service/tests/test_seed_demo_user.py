
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from app.services.user_service import UserAlreadyExistsError

from scripts import seed_demo_user


@pytest.fixture
def seed_setup(monkeypatch):
    db = MagicMock()
    session = MagicMock()
    session.__enter__.return_value = db

    monkeypatch.setattr(seed_demo_user, "SessionLocal", lambda: session)
    monkeypatch.setattr(
        seed_demo_user,
        "get_settings",
        lambda: SimpleNamespace(APP_ENV="development"),
    )
    monkeypatch.setenv("DEMO_USERNAME", "demo_user_test")
    monkeypatch.setenv("DEMO_EMAIL", "demo-test@example.com")
    monkeypatch.setenv("DEMO_PASSWORD", "TestPassword123!")

    return db


def test_seed_creates_new_user(seed_setup, monkeypatch, capsys):
    seed_setup.scalar.return_value = None

    register = MagicMock(
        return_value=SimpleNamespace(username="demo_user_test")
    )
    monkeypatch.setattr(seed_demo_user, "register_user", register)

    seed_demo_user.main()

    register.assert_called_once()
    assert "created successfully" in capsys.readouterr().out


def test_seed_skips_existing_user(seed_setup, monkeypatch, capsys):
    seed_setup.scalar.return_value = SimpleNamespace(
        username="demo_user_test",
        email="demo-test@example.com",
    )

    register = MagicMock()
    monkeypatch.setattr(seed_demo_user, "register_user", register)

    seed_demo_user.main()

    register.assert_not_called()
    assert "already exists. Skipping." in capsys.readouterr().out


def test_seed_rejects_conflicting_account(seed_setup, monkeypatch):
    seed_setup.scalar.return_value = SimpleNamespace(
        username="another_user",
        email="demo-test@example.com",
    )

    register = MagicMock()
    monkeypatch.setattr(seed_demo_user, "register_user", register)

    with pytest.raises(SystemExit, match="different account"):
        seed_demo_user.main()

    register.assert_not_called()


def test_seed_rejects_production(seed_setup, monkeypatch):
    monkeypatch.setattr(
        seed_demo_user,
        "get_settings",
        lambda: SimpleNamespace(APP_ENV="production"),
    )

    with pytest.raises(SystemExit, match="only in development"):
        seed_demo_user.main()


def test_seed_requires_password(seed_setup, monkeypatch):
    monkeypatch.delenv("DEMO_PASSWORD")

    with pytest.raises(SystemExit, match="Set DEMO_PASSWORD"):
        seed_demo_user.main()


def test_seed_handles_registration_conflict(seed_setup, monkeypatch):
    seed_setup.scalar.return_value = None

    monkeypatch.setattr(
        seed_demo_user,
        "register_user",
        MagicMock(
            side_effect=UserAlreadyExistsError(
                "USERNAME_TAKEN",
                "Username is already registered",
            )
        ),
    )

    with pytest.raises(SystemExit, match="Could not seed demo user"):
        seed_demo_user.main()
