from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

ProjectKey = Annotated[
    str,
    StringConstraints(
        min_length=2,
        max_length=10,
        pattern=r"^[A-Za-z]+$",
    ),
]


class ProjectCreate(BaseModel):
    project_key: ProjectKey


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_key: str
