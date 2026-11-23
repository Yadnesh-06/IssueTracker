from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

CONFIG_FILE = Path(__file__).resolve()

ROOT_DIR = next(
    (parent for parent in CONFIG_FILE.parents if (parent / "pyproject.toml").is_file()),
    CONFIG_FILE.parents[2],
)


class Settings(BaseSettings):
    APP_NAME: str = "IssueTracker Auth Service"
    APP_ENV: str = "development"
    DEBUG: bool = False

    # AWS S3 configuration
    S3_BUCKET_NAME: str | None = None
    S3_REGION: str = "ap-southeast-2"
    SES_REGION: str = "ap-southeast-2"
    SES_AWS_PROFILE: str | None = None
    S3_PRESIGNED_URL_EXPIRE_SECONDS: int = 900
    SES_API_ACCESS_KEY_ID: str | None = None
    SES_API_SECRET_ACCESS_KEY: str | None = None

    JWT_ALGORITHM: Literal["RS256"] = "RS256"
    JWT_PUBLIC_KEY: str | None = None
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    REFRESH_COOKIE_NAME: str = "refresh_token"
    REFRESH_COOKIE_PATH: str = "/api/auth"
    REFRESH_COOKIE_SAMESITE: Literal["lax"] = "lax"

    FRONTEND_ORIGIN: str = "http://localhost:5173"
    INTERNAL_SERVICE_TOKEN: str | None = None

    JWT_PRIVATE_KEY_PATH: Path = Field(
        default=ROOT_DIR / "secrets" / "jwt" / "private.pem"
    )

    AUTH_DB_PASSWORD: str = Field(...)
    AUTH_DB_HOST: str = "127.0.0.1"
    AUTH_DB_PORT: int = 5433
    AUTH_DB_NAME: str = "auth_db"

    # SMTP configuration (Amazon SES)
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM_EMAIL: str | None = None
    SMTP_USE_STARTTLS: bool = True
    SMTP_TIMEOUT_SECONDS: int = 10

    # Password reset configuration
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 30
    PASSWORD_RESET_URL: str = "http://localhost:5173/reset-password"

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+psycopg://auth_user:{self.AUTH_DB_PASSWORD}"
            f"@{self.AUTH_DB_HOST}:{self.AUTH_DB_PORT}/{self.AUTH_DB_NAME}"
        )

    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
