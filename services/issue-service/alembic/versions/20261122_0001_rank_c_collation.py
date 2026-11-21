"""use binary collation for base62 issue ranks

Revision ID: 20261122_0001
Revises: 20261121_0001
Create Date: 2026-11-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261122_0001"
down_revision: str | None = "20261121_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_issues_project_rank", table_name="issues")
    op.alter_column(
        "issues",
        "rank",
        existing_type=sa.String(length=64),
        type_=sa.String(length=64, collation="C"),
        existing_nullable=False,
    )
    op.create_index(
        "ix_issues_project_rank",
        "issues",
        ["project_id", "rank"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_issues_project_rank", table_name="issues")
    op.alter_column(
        "issues",
        "rank",
        existing_type=sa.String(length=64, collation="C"),
        type_=sa.String(length=64),
        existing_nullable=False,
    )
    op.create_index(
        "ix_issues_project_rank",
        "issues",
        ["project_id", "rank"],
        unique=False,
    )
