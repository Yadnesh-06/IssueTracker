"""merge password reset and profile migrations

Revision ID: d32c405ab726
Revises: 17bd7a6de002, f63dfd47a0d6
Create Date: 2026-11-18 19:24:25.940058
"""

from collections.abc import Sequence

revision: str = "d32c405ab726"
down_revision: str | None = ("17bd7a6de002", "f63dfd47a0d6")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
