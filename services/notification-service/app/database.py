import os

from sqlalchemy.orm import DeclarativeBase, sessionmaker

from common.database import create_db_engine

class Base(DeclarativeBase):
    """Base class for Notification Service database model."""
    pass

database_url = os.getenv("DATABASE_URL")

engine = create_db_engine(database_url) if database_url else None

SessionLocal = (
    sessionmaker(
        bind = engine,
        autoflush=False,
        expire_on_commit=False,
    )

    if engine is not None
    else None
)

def get_db():
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL nust be configured")

    with SessionLocal() as session:
        yield session

        