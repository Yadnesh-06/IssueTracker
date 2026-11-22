import pytest
from common.tests.backend_support import configure_database
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

configure_database("TEST_ISSUE_DATABASE_URL", "issue_test_db")

from app.database import engine, get_db
from app.main import app


@pytest.fixture
def db_session():
    if engine is None:
        raise RuntimeError("Database is not configured for tests")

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
