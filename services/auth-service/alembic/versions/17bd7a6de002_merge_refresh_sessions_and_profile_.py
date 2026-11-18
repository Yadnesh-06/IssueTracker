"""merge refresh sessions and profile migrations

Revision ID: 17bd7a6de002
Revises: a8752a88dbc6, 349882cce9a7
Create Date: 2026-11-18 17:47:42.628567
"""

from collections.abc import Sequence

revision: str = "17bd7a6de002"
down_revision: str | None = ("a8752a88dbc6", "349882cce9a7")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
