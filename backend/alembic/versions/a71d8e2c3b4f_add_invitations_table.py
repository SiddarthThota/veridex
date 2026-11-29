"""Add invitations table.

Revision ID: a71d8e2c3b4f
Revises: f60c3e7b0d51
Create Date: 2026-11-29 11:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a71d8e2c3b4f"
down_revision: str | None = "f60c3e7b0d51"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Create enum type for invitation status
    invitation_status_enum = postgresql.ENUM(
        "PENDING", "ACCEPTED", "REVOKED", "EXPIRED", name="invitationstatus", create_type=False
    )
    invitation_status_enum.create(op.get_bind(), checkfirst=True)

    # Reference existing role enum
    role_enum = postgresql.ENUM(
        "ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER", name="role", create_type=False
    )

    op.create_table(
        "invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("role", role_enum, nullable=False),
        sa.Column("invited_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("status", invitation_status_enum, server_default="PENDING", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index(op.f("ix_invitations_organization_id"), "invitations", ["organization_id"])
    op.create_index(op.f("ix_invitations_email"), "invitations", ["email"])
    op.create_index(op.f("ix_invitations_invited_by_id"), "invitations", ["invited_by_id"])
    op.create_index(op.f("ix_invitations_token_hash"), "invitations", ["token_hash"], unique=True)
    op.create_index(op.f("ix_invitations_status"), "invitations", ["status"])
    op.create_index("ix_invitations_org_status", "invitations", ["organization_id", "status"])
    op.create_index(
        "ix_invitations_org_email_pending",
        "invitations",
        ["organization_id", "email"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )


def downgrade() -> None:
    op.drop_index("ix_invitations_org_email_pending", table_name="invitations")
    op.drop_index("ix_invitations_org_status", table_name="invitations")
    op.drop_index(op.f("ix_invitations_status"), table_name="invitations")
    op.drop_index(op.f("ix_invitations_token_hash"), table_name="invitations")
    op.drop_index(op.f("ix_invitations_invited_by_id"), table_name="invitations")
    op.drop_index(op.f("ix_invitations_email"), table_name="invitations")
    op.drop_index(op.f("ix_invitations_organization_id"), table_name="invitations")
    op.drop_table("invitations")

    invitation_status_enum = postgresql.ENUM(
        "PENDING", "ACCEPTED", "REVOKED", "EXPIRED", name="invitationstatus"
    )
    invitation_status_enum.drop(op.get_bind(), checkfirst=True)
