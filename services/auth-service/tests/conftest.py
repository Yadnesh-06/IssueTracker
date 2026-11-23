import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from common.tests.backend_support import configure_jwt, verify_test_database
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

auth_url = verify_test_database("TEST_AUTH_DATABASE_URL", "auth_test_db")
if auth_url.username != "auth_user" or not re.fullmatch(r"[a-zA-Z0-9_-]+", auth_url.password):
    raise pytest.UsageError("Auth test credentials require auth_user and a URL-safe password")

os.environ.update(
    AUTH_DB_HOST=auth_url.host,
    AUTH_DB_PORT=str(auth_url.port),
    AUTH_DB_NAME=auth_url.database,
    AUTH_DB_PASSWORD=auth_url.password,
)
os.environ.pop("DATABASE_URL", None)
jwt_directory = TemporaryDirectory(prefix="issuetracker-auth-jwt-")
configure_jwt(Path(jwt_directory.name))

from app.database import engine, get_db
from app.main import app


def pytest_unconfigure():
    jwt_directory.cleanup()


@pytest.fixture
def db_session():
    connection = engine.connect()
    transaction = connection.begin()

    TestingSessionLocal = sessionmaker(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        transaction.rollback()
        connection.close()


@pytest.fixture(autouse=True)
def mock_registration_ses_verification(monkeypatch):
    """Prevent automated registrations from contacting Amazon SES."""

    monkeypatch.setattr(
        "app.api.auth.request_email_verification",
        lambda email: "PENDING",
    )


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
