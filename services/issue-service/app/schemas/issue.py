from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models import IssueLinkType, IssuePriority, IssueStatus, IssueType


def require_issue_text(value: str) -> str:
    if not value.strip():
        raise ValueError("Must contain non-whitespace text")
    return value


IssueText = Annotated[str, AfterValidator(require_issue_text)]
AssignablePriority = Literal[
    IssuePriority.LOW, IssuePriority.MEDIUM, IssuePriority.HIGH
]


class IssueCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    type: IssueType
    title: IssueText = Field(min_length=1, max_length=200)
    description: IssueText
    priority: AssignablePriority
    assignee_id: UUID | None = None
    parent_id: UUID | None = None
    sprint_id: UUID | None = None
    labels: list[str] = Field(default_factory=list)
    story_points: Decimal | None = Field(
        default=None,
        ge=0,
        le=Decimal("9999.9"),
    )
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


class IssuePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID | None = Field(default=None, exclude=True)
    parent_id: UUID | None = Field(default=None, exclude=True)
    sprint_id: UUID | None = None
    type: IssueType | None = None
    title: IssueText | None = Field(default=None, min_length=1, max_length=200)
    description: IssueText | None = None
    status: IssueStatus | None = None
    priority: AssignablePriority | None = None
    assignee_id: UUID | None = None
    labels: list[str] | None = None
    story_points: Decimal | None = Field(
        default=None,
        ge=0,
        le=Decimal("9999.9"),
    )
    start_date: date | None = None
    due_date: date | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_null_non_nullable_fields(cls, value):
        if isinstance(value, dict):
            invalid_fields = [
                field
                for field in (
                    "type",
                    "title",
                    "description",
                    "status",
                    "priority",
                    "labels",
                )
                if field in value and value[field] is None
            ]
            if invalid_fields:
                raise ValueError(f"Fields cannot be null: {', '.join(invalid_fields)}")

        return value

    @field_validator("labels", mode="before")
    @classmethod
    def normalize_labels(cls, value):
        if value is None or not isinstance(value, list):
            return value
        if not all(isinstance(label, str) for label in value):
            return value

        labels = sorted({label.strip().lower() for label in value})
        if len(labels) > 10:
            raise ValueError("At most 10 labels are allowed")
        if any(not 1 <= len(label) <= 30 for label in labels):
            raise ValueError("Labels must be between 1 and 30 characters")

        return labels


class IssueReplace(IssuePatch):
    type: IssueType
    title: IssueText = Field(min_length=1, max_length=200)
    description: IssueText
    status: IssueStatus
    priority: AssignablePriority
    assignee_id: UUID | None
    labels: list[str]
    story_points: Decimal | None = Field(ge=0, le=Decimal("9999.9"))
    start_date: date | None
    due_date: date | None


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
    sprint_id: UUID | None = None
    labels: list[str]
    story_points: Decimal | None
    start_date: date | None
    due_date: date | None
    rank: str
    created_at: datetime
    updated_at: datetime


class IssueInternalLookup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    key: str
    title: str
    type: IssueType
    status: IssueStatus
    priority: IssuePriority
    assignee_id: UUID | None
    parent_id: UUID | None
    project_member_ids: list[UUID] = Field(default_factory=list)


class IssueListItem(BaseModel):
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
    sprint_id: UUID | None = None
    parent_key: str | None
    labels: list[str]
    story_points: Decimal | None
    due_date: date | None
    rank: str
    updated_at: datetime


class IssueListResponse(BaseModel):
    items: list[IssueListItem]
    total: int
    limit: int
    offset: int


class IssueRankUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    before_id: UUID | None = None
    after_id: UUID | None = None


class IssueRankResponse(BaseModel):
    id: UUID
    rank: str


class IssueSubtaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    title: str
    status: IssueStatus
    assignee_id: UUID | None
    priority: IssuePriority
    type: IssueType


class IssueLinkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    linked_issue_id: UUID
    link_type: IssueLinkType


class IssueLinkResponse(BaseModel):
    linked_issue_id: UUID
    linked_issue_key: str
    linked_issue_title: str
    link_type: str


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
    sprint_id: UUID | None = None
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
    issue_links: list[IssueLinkResponse] = []
