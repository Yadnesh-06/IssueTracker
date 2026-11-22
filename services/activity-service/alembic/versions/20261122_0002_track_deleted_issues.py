"""Track issue deletions independently of timeline entries."""

import sqlalchemy as sa
from alembic import op

revision = "20261122_0002"
down_revision = "20261121_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deleted_issues",
        sa.Column("issue_id", sa.Uuid(), primary_key=True),
    )


def downgrade() -> None:
    op.drop_table("deleted_issues")
