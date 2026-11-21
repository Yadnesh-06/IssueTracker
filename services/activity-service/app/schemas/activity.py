from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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

class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=10000)


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    issue_id: UUID
    actor_id: UUID
    body: str
    created_at: datetime
