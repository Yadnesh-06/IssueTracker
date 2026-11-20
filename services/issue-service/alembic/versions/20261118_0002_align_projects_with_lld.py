"""Align projects table with LLD."""

import sqlalchemy as sa
from alembic import op

revision = "20261118_0002"
down_revision = "20261118_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Remove old constraints before renaming the column.
    op.drop_constraint(
        "ck_projects_project_key_format",
        "projects",
        type_="check",
    )
    op.drop_constraint(
        "uq_projects_project_key",
        "projects",
        type_="unique",
    )

    op.alter_column(
        "projects",
        "project_key",
        new_column_name="key",
        existing_type=sa.String(length=10),
    )

    # Check whether uppercasing existing keys would create duplicates.
    duplicate_keys = (
        op.get_bind()
        .execute(
            sa.text(
                """
            SELECT UPPER("key")
            FROM projects
            GROUP BY UPPER("key")
            HAVING COUNT(*) > 1
            """
            )
        )
        .fetchall()
    )

    if duplicate_keys:
        raise RuntimeError(
            "Cannot normalize project keys: duplicate keys would be created."
        )

    # Normalize existing keys to uppercase.
    op.execute('UPDATE projects SET "key" = UPPER("key")')

    # Add the columns required by the LLD.
    op.add_column(
        "projects",
        sa.Column("name", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "projects",
        sa.Column(
            "issue_counter",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "projects",
        sa.Column("created_by", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "projects",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=True,
        ),
    )

    # Give existing projects a temporary name based on their key.
    op.execute('UPDATE projects SET name = "key" WHERE name IS NULL')

    op.alter_column(
        "projects",
        "name",
        existing_type=sa.String(length=100),
        nullable=False,
    )
    op.alter_column(
        "projects",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )

    # Recreate constraints using the LLD naming and key format.
    op.create_check_constraint(
        "ck_projects_key_format",
        "projects",
        "\"key\" ~ '^[A-Z]{2,10}$'",
    )
    op.create_unique_constraint(
        "uq_projects_key",
        "projects",
        ["key"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_projects_key",
        "projects",
        type_="unique",
    )
    op.drop_constraint(
        "ck_projects_key_format",
        "projects",
        type_="check",
    )

    op.drop_column("projects", "created_at")
    op.drop_column("projects", "created_by")
    op.drop_column("projects", "issue_counter")
    op.drop_column("projects", "name")

    op.alter_column(
        "projects",
        "key",
        new_column_name="project_key",
        existing_type=sa.String(length=10),
    )

    op.create_check_constraint(
        "ck_projects_project_key_format",
        "projects",
        "project_key ~ '^[A-Za-z]{2,10}$'",
    )
    op.create_unique_constraint(
        "uq_projects_project_key",
        "projects",
        ["project_key"],
    )
