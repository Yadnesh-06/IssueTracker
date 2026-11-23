import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserRegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", value):
            raise ValueError(
                "Username must contain only letters, numbers, and underscores"
            )
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).lower()

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError("Display name cannot be empty")

        return value


class UserResponse(BaseModel):
    id: uuid.UUID
    username: str
    email: str | None
    display_name: str | None
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RegistrationResponse(UserResponse):
    email_verification_status: Literal["PENDING", "SUCCESS", "UNAVAILABLE"]

class UserProfileResponse(UserResponse):
    bio: str | None = None
    job_title: str | None = None
    profile_picture_url: str | None = None


class UserProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(
        default=None,
        max_length=100,
    )
    bio: str | None = Field(
        default=None,
        max_length=500,
    )
    job_title: str | None = Field(
        default=None,
        max_length=100,
    )

    model_config = ConfigDict(extra="forbid")

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()

        return value or None

    @field_validator("bio", "job_title")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()

        return value or None



class UserSearchResult(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str | None
    profile_picture_url: str | None = None


class UserSearchResponse(BaseModel):
    users: list[UserSearchResult]


class UserBatchRequest(BaseModel):
    user_ids: list[uuid.UUID] = Field(
        min_length=1,
        max_length=100,
    )

    model_config = ConfigDict(extra="forbid")


class UserBatchResult(BaseModel):
    id: uuid.UUID
    username: str | None = None
    display_name: str | None = None
    profile_picture_url: str | None = None


class UserBatchResponse(BaseModel):
    users: list[UserBatchResult]
