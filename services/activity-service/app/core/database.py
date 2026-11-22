import os

from common.database import create_db_engine
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

database_url = os.getenv("DATABASE_URL")

engine: Engine | None = (
    create_db_engine(database_url)
    if database_url
    else None
)

SessionLocal = (
    sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )
    if engine is not None
    else None
)
