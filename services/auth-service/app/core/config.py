from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    APP_NAME: str = "IssueTracker Auth Service"
    APP_ENV: str = "development"
    DEBUG: bool = False

    # AWS S3 configuration
    S3_BUCKET_NAME: str | None = None
    S3_REGION: str = "ap-southeast-2"
    S3_PRESIGNED_URL_EXPIRE_SECONDS: int = 900

    JWT_ALGORITHM: Literal["RS256"] = "RS256"

    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    JWT_PRIVATE_KEY_PATH: Path = (
        Path(__file__).resolve().parents[4] / "secrets" / "jwt" / "private.pem"
    )

    DATABASE_URL: str

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
