import os

from common.database import create_db_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    """Base class for Issue service database models."""


database_url = os.getenv("DATABASE_URL")

engine = create_db_engine(database_url) if database_url else None

SessionLocal = (
    sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )
    if engine is not None
    else None
)


def get_db():
    """Provide a database session for the lifetime of a request."""
    if SessionLocal is None:
        raise RuntimeError("Database is not configured")

    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
