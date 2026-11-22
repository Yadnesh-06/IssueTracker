"""Test-only PostgreSQL and signing-key configuration."""

import os
from pathlib import Path
from uuid import UUID

import psycopg
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


def _normalize_directory(path: str) -> str:
    return path.replace("\\", "/").rstrip("/")


def verify_test_database(variable: str, database: str, *, required: bool = True) -> URL | None:
    value = os.getenv(variable)
    if not value:
        if required:
            raise pytest.UsageError(f"Set {variable} for the disposable backend test suite")
        return None

    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise pytest.UsageError(f"{variable} is not a valid test database URL") from None

    expected_directory = os.getenv("TEST_POSTGRES_DATA_DIRECTORY")
    run_id = os.getenv("TEST_POSTGRES_RUN_ID")
    try:
        expected_run_id = UUID(run_id).hex if run_id else None
    except ValueError:
        raise pytest.UsageError("TEST_POSTGRES_RUN_ID must be a UUID") from None
    if (
        url.drivername != "postgresql+psycopg"
        or url.host != "127.0.0.1"
        or not url.port
        or url.database != database
        or not url.username
        or not url.password
        or url.query
        or not expected_directory
        or not expected_run_id
        or any(name.upper().startswith("PG") for name in os.environ)
    ):
        raise pytest.UsageError(
            f"{variable} requires a dedicated loopback database and "
            "its data directory and run ID, with no libpq environment overrides"
        )

    try:
        with psycopg.connect(
            host=url.host, port=url.port, dbname=url.database,
            user=url.username, password=url.password, connect_timeout=5,
            autocommit=True,
        ) as connection:
            row = connection.execute(
                "SELECT current_database(), current_setting('data_directory'), "
                "current_setting('issuetracker.test_run', true)"
            ).fetchone()
    except psycopg.Error:
        raise pytest.UsageError(f"Could not verify the disposable target for {variable}") from None

    if (
        row is None
        or row[0] != database
        or _normalize_directory(row[1]) != _normalize_directory(expected_directory)
        or row[2] != expected_run_id
    ):
        raise pytest.UsageError(f"{variable} did not reach the expected disposable database")
    return url


def configure_database(variable: str, database: str, *, required: bool = True) -> None:
    url = verify_test_database(variable, database, required=required)
    os.environ.pop("DATABASE_URL", None)
    if url is not None:
        os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)


def configure_jwt(directory: Path) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = directory / "private.pem"
    public = directory / "public.pem"
    private.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ))
    public.write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    ))
    os.environ["JWT_PRIVATE_KEY_PATH"] = str(private)
    os.environ["JWT_PUBLIC_KEY_PATH"] = str(public)
    os.environ["JWT_PUBLIC_KEY"] = public.read_text(encoding="ascii")
