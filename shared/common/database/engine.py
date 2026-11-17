
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine


def create_db_engine(database_url: str) -> Engine:
    """
    Create a SQLAlchemy engine for a service database.
    """
    if not database_url or not database_url.strip():
        raise ValueError("DATABASE_URL must be configured")

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_timeout=5,
        connect_args={"connect_timeout": 5},
    )
