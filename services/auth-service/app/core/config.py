from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    APP_NAME: str = "IssueTracker Auth Service"
    APP_ENV: str = "development"
    DEBUG: bool = False

    JWT_ALGORITHM: Literal["RS256"] = "RS256"

    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    REFRESH_COOKIE_NAME: str = "refresh_token"
    REFRESH_COOKIE_PATH: str = "/api/auth"
    REFRESH_COOKIE_SAMESITE: Literal["lax"] = "lax"

    FRONTEND_ORIGIN: str = "http://localhost:5173"

    JWT_PRIVATE_KEY_PATH: Path = (
        Path(__file__).resolve().parents[4] / "secrets" / "jwt" / "private.pem"
    )

    DATABASE_URL: str

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
