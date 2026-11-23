"""create issue links

Revision ID: 20261122_0002
Revises: 20261122_0001
Create Date: 2026-11-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261122_0002"
down_revision: str | None = "20261122_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    link_type = postgresql.ENUM(
        "blocks",
        "relates_to",
        "duplicates",
        name="issue_link_type",
        create_type=False,
    )
    link_type.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "issue_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("issue_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("linked_issue_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("link_type", link_type, nullable=False),
        sa.CheckConstraint(
            "issue_id <> linked_issue_id",
            name="ck_issue_links_no_self_link",
        ),
        sa.ForeignKeyConstraint(
            ["issue_id"],
            ["issues.id"],
            name="fk_issue_links_issue_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["linked_issue_id"],
            ["issues.id"],
            name="fk_issue_links_linked_issue_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "issue_id",
            "linked_issue_id",
            name="uq_issue_links_pair",
        ),
    )
    op.create_index(
        "ix_issue_links_linked_issue",
        "issue_links",
        ["linked_issue_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_issue_links_linked_issue", table_name="issue_links")
    op.drop_table("issue_links")
    sa.Enum(name="issue_link_type").drop(op.get_bind(), checkfirst=True)
