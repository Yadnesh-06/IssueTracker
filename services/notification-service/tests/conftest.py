import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from common.tests.backend_support import configure_database, configure_jwt

configure_database("TEST_NOTIFICATION_DATABASE_URL", "notify_us044_test", required=False)

from app.database import engine


@pytest.fixture(scope="session")
def test_engine():
    if engine is None:
        pytest.skip("TEST_NOTIFICATION_DATABASE_URL is not configured")
    yield engine
    engine.dispose()


@pytest.fixture
def jwt_verification_key(monkeypatch):
    for variable in ("JWT_PUBLIC_KEY", "JWT_PUBLIC_KEY_PATH", "JWT_PRIVATE_KEY_PATH"):
        monkeypatch.delenv(variable, raising=False)
    with TemporaryDirectory(prefix="issuetracker-notification-jwt-") as directory:
        configure_jwt(Path(directory))
        try:
            yield
        finally:
            for variable in ("JWT_PUBLIC_KEY", "JWT_PUBLIC_KEY_PATH", "JWT_PRIVATE_KEY_PATH"):
                os.environ.pop(variable, None)
