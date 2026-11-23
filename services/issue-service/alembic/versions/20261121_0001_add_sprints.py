"""add sprint management

Revision ID: 20261121_0001
Revises: 2358a41bf76c
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261121_0001"
down_revision: str | None = "2358a41bf76c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    sprint_state = postgresql.ENUM(
        "planned", "active", "completed", name="sprint_state", create_type=False
    )
    sprint_state.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "sprints",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("goal", sa.Text(), nullable=True),
        sa.Column("state", sprint_state, server_default="planned", nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_sprints_project_id_projects"
        ),
    )
    op.create_index(
        "ux_sprints_one_active",
        "sprints",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("state = 'active'"),
    )
    op.add_column(
        "issues", sa.Column("sprint_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_issues_sprint_id_sprints", "issues", "sprints", ["sprint_id"], ["id"]
    )
    op.create_index("ix_issues_sprint", "issues", ["sprint_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_issues_sprint", table_name="issues")
    op.drop_constraint("fk_issues_sprint_id_sprints", "issues", type_="foreignkey")
    op.drop_column("issues", "sprint_id")
    op.drop_index("ux_sprints_one_active", table_name="sprints")
    op.drop_table("sprints")
    sa.Enum(name="sprint_state").drop(op.get_bind(), checkfirst=True)
