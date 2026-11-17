from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    APP_NAME: str = "IssueTracker Auth Service"
    APP_ENV: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str = (
    "postgresql+psycopg://issuetracker:IssueTracker_Local_DB_2026_Strong!@127.0.0.1:5433/auth_db"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
