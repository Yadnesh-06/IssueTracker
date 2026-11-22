import enum
import uuid

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class IssueLinkType(str, enum.Enum):
    BLOCKS = "blocks"
    RELATES_TO = "relates_to"
    DUPLICATES = "duplicates"


class IssueLink(Base):
    __tablename__ = "issue_links"
    __table_args__ = (
        CheckConstraint(
            "issue_id <> linked_issue_id",
            name="ck_issue_links_no_self_link",
        ),
        UniqueConstraint(
            "issue_id",
            "linked_issue_id",
            name="uq_issue_links_pair",
        ),
        Index("ix_issue_links_linked_issue", "linked_issue_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    issue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("issues.id", name="fk_issue_links_issue_id", ondelete="CASCADE"),
        nullable=False,
    )
    linked_issue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "issues.id",
            name="fk_issue_links_linked_issue_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    link_type: Mapped[IssueLinkType] = mapped_column(
        Enum(
            IssueLinkType,
            name="issue_link_type",
            values_callable=lambda cls: [item.value for item in cls],
        ),
        nullable=False,
    )
