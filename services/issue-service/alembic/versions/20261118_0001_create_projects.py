"""Create projects table."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261118_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "project_key",
            sa.String(length=10),
            nullable=False,
        ),
        sa.CheckConstraint(
            "project_key ~ '^[A-Za-z]{2,10}$'",
            name="ck_projects_project_key_format",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_key",
            name="uq_projects_project_key",
        ),
    )


def downgrade() -> None:
    op.drop_table("projects")
