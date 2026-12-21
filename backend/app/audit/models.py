"""Append-only tamper-evident audit models and PostgreSQL immutability trigger."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    DDL,
    JSON,
    BigInteger,
    DateTime,
    Enum,
    Index,
    Integer,
    String,
    UniqueConstraint,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDMixin


class ActorType(enum.StrEnum):
    """Supported actor categories for audit events."""

    USER = "USER"
    SYSTEM = "SYSTEM"
    AGENT = "AGENT"


class AuditChainHead(Base):
    """Per-organization hash-chain head state for serialized append-only auditing."""

    __tablename__ = "audit_chain_heads"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
    )
    last_sequence: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    last_event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class AuditEvent(Base, UUIDMixin):
    """Append-only, hash-chained audit event record."""

    __tablename__ = "audit_events"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        index=True,
        nullable=False,
    )
    sequence_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        index=True,
    )
    actor_type: Mapped[ActorType] = mapped_column(Enum(ActorType), nullable=False)
    actor_display: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),  # type: ignore[no-untyped-call]
        nullable=False,
        default=dict,
    )
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    hash_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("organization_id", "sequence_number", name="uq_audit_events_org_seq"),
        Index("ix_audit_events_org_occurred", "organization_id", "occurred_at"),
        Index("ix_audit_events_org_event_type", "organization_id", "event_type"),
        Index("ix_audit_events_org_resource", "organization_id", "resource_type", "resource_id"),
        Index("ix_audit_events_org_actor", "organization_id", "actor_user_id", "occurred_at"),
    )


_AUDIT_TRIGGER_FUNCTION_DDL = DDL(  # type: ignore[no-untyped-call]
    """
    CREATE OR REPLACE FUNCTION prevent_audit_event_mutation()
    RETURNS TRIGGER AS $$
    BEGIN
        RAISE EXCEPTION 'audit_events is append-only: %% operations are forbidden', TG_OP;
    END;
    $$ LANGUAGE plpgsql;
    """
)

_AUDIT_DROP_TRIGGER_DDL = DDL(  # type: ignore[no-untyped-call]
    "DROP TRIGGER IF EXISTS trg_prevent_audit_event_mutation ON audit_events;"
)

_AUDIT_CREATE_TRIGGER_DDL = DDL(  # type: ignore[no-untyped-call]
    """
    CREATE TRIGGER trg_prevent_audit_event_mutation
    BEFORE UPDATE OR DELETE ON audit_events
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_event_mutation();
    """
)

event.listen(
    AuditEvent.__table__,
    "after_create",
    _AUDIT_TRIGGER_FUNCTION_DDL.execute_if(dialect="postgresql"),
)
event.listen(
    AuditEvent.__table__,
    "after_create",
    _AUDIT_DROP_TRIGGER_DDL.execute_if(dialect="postgresql"),
)
event.listen(
    AuditEvent.__table__,
    "after_create",
    _AUDIT_CREATE_TRIGGER_DDL.execute_if(dialect="postgresql"),
)
