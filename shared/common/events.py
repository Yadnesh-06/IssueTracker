
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, ConfigDict


class EventMeta(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str | None = None


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event_id: UUID
    type: str = Field(
        min_length=3,
        pattern=r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$",
    )
    version: int = Field(ge=1)
    occurred_at: datetime
    payload: dict[str, Any]
    meta: EventMeta = Field(default_factory=EventMeta)


def build_event(
    type: str,
    payload: dict[str, Any],
    version: int = 1,
    request_id: str | None = None,
) -> EventEnvelope:
    return EventEnvelope(
        event_id=uuid4(),
        type=type,
        version=version,
        occurred_at=datetime.now(timezone.utc),
        payload=payload,
        meta=EventMeta(request_id=request_id),
    )
