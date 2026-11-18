from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

ProjectKey = Annotated[
    str,
    StringConstraints(
        min_length=2,
        max_length=10,
        pattern=r"^[A-Z]{2,10}$",
    ),
]

ProjectName = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=100,
    ),
]


class ProjectCreate(BaseModel):
    key: ProjectKey
    name: ProjectName


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    name: str
    issue_counter: int
    created_by: UUID | None
    created_at: datetime
