"""add email verification fields

Revision ID: 5a5a31170208
Revises: d32c405ab726
Create Date: 2026-11-20 05:15:37.356612
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5a5a31170208"
down_revision: str | None = "d32c405ab726"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "email_verified",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "email_verification_requested_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "email_verification_requested_at")
    op.drop_column("users", "email_verified")
