from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ActivityEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    issue_id: UUID
    type: str = Field(validation_alias="entry_type")
    actor_id: UUID
    body: str | None
    data: dict[str, Any]
    created_at: datetime
    edited_at: datetime | None


class ActivityResponse(BaseModel):
    items: list[ActivityEntryResponse]
    next_cursor: str | None
    worklog_total_minutes: int | None = None


class CommentWrite(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)

    @field_validator("body")
    @classmethod
    def require_non_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Comment cannot be empty")
        return value


class WorklogWrite(BaseModel):
    minutes: int = Field(ge=1, le=1440)
    body: str | None = Field(default=None, max_length=10_000)
    started_at: datetime | None = None

    @field_validator("started_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("started_at must include a timezone")
        return value


class ParticipantsResponse(BaseModel):
    participants: list[UUID]
