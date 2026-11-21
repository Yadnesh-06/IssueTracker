"""Create timeline entries table.

Revision ID: 20261121_0001
Revises:
Create Date: 2026-11-21
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20261121_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "timeline_entries",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "issue_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "type",
            sa.String(length=32),
            nullable=False,
        ),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column(
            "data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "event_id",
            sa.String(length=80),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "edited_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "deleted_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.UniqueConstraint(
            "event_id",
            name="uq_timeline_entries_event_id",
        ),
    )

    op.create_index(
        "ix_timeline_issue_created",
        "timeline_entries",
        ["issue_id", "created_at", "id"],
    )

    op.create_index(
        "ux_timeline_one_created",
        "timeline_entries",
        ["issue_id"],
        unique=True,
        postgresql_where=sa.text("type = 'created'"),
    )

    op.create_index(
        "ix_timeline_actor",
        "timeline_entries",
        ["issue_id", "actor_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_timeline_actor",
        table_name="timeline_entries",
    )
    op.drop_index(
        "ux_timeline_one_created",
        table_name="timeline_entries",
    )
    op.drop_index(
        "ix_timeline_issue_created",
        table_name="timeline_entries",
    )
    op.drop_table("timeline_entries")
