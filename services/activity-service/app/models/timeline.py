from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DeletedIssue(Base):
    __tablename__ = "deleted_issues"

    issue_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)


class TimelineEntry(Base):
    __tablename__ = "timeline_entries"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    issue_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )

    entry_type: Mapped[str] = mapped_column(
        "type",
        String(32),
        nullable=False,
    )

    actor_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )

    body: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    data: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    event_id: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    edited_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("event_id", name="uq_timeline_entries_event_id"),
        Index(
            "ix_timeline_issue_created",
            "issue_id",
            "created_at",
            "id",
        ),
        Index(
            "ux_timeline_one_created",
            "issue_id",
            unique=True,
            postgresql_where=text("type = 'created'"),
        ),
        Index(
            "ix_timeline_actor",
            "issue_id",
            "actor_id",
        ),
    )
