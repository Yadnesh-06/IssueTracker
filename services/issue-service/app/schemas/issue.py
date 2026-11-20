from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import IssuePriority, IssueStatus, IssueType


class IssueCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    type: IssueType
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    priority: IssuePriority = IssuePriority.NONE
    assignee_id: UUID | None = None
    parent_id: UUID | None = None
    labels: list[str] = Field(default_factory=list)
    story_points: Decimal | None = Field(default=None, ge=0)
    start_date: date | None = None
    due_date: date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if (
            self.start_date is not None
            and self.due_date is not None
            and self.start_date > self.due_date
        ):
            raise ValueError("Start date cannot be after due date")

        return self


class IssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    number: int
    key: str
    type: IssueType
    title: str
    description: str | None
    status: IssueStatus
    priority: IssuePriority
    reporter_id: UUID
    assignee_id: UUID | None
    parent_id: UUID | None
    labels: list[str]
    story_points: Decimal | None
    start_date: date | None
    due_date: date | None
    rank: str
    created_at: datetime
    updated_at: datetime


class IssueSubtaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    title: str
    status: IssueStatus
    assignee_id: UUID | None
    type: IssueType


class IssueDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    type: IssueType
    title: str
    status: IssueStatus
    priority: IssuePriority
    assignee_id: UUID | None
    reporter_id: UUID
    parent_id: UUID | None
    parent_key: str | None
    labels: list[str]
    story_points: Decimal | None
    due_date: date | None
    rank: str
    updated_at: datetime
    project_id: UUID
    description: str | None
    start_date: date | None
    created_at: datetime
    subtasks: list[IssueSubtaskResponse]
