"""Add is_verified column to users table.

Revision ID: f60c3e7b0d51
Revises: e59b2f6a9c40
Create Date: 2026-11-23 14:25:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f60c3e7b0d51"
down_revision: str | None = "e59b2f6a9c40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Add is_verified column to users with server_default=true for existing rows
    op.add_column(
        "users",
        sa.Column("is_verified", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    # Alter server_default to false for newly created accounts
    op.alter_column("users", "is_verified", server_default=sa.text("false"))


def downgrade() -> None:
    op.drop_column("users", "is_verified")
