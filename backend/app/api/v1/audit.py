"""Tamper-evident audit log querying and chain verification API routes."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditEvent
from app.audit.service import audit_service
from app.auth.deps import RequireRole
from app.database.session import get_db
from app.governance.models import GovernanceDecision
from app.users.models import Role, User

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditLogItem(BaseModel):
    """Schema for a unified, hash-chained audit event."""

    id: uuid.UUID
    sequence_number: int
    timestamp: datetime
    event_type: str
    actor: str
    actor_role: str | None = None
    actor_type: str
    actor_user_id: uuid.UUID | None = None
    resource_type: str
    resource_id: str | None = None
    resource_name: str
    decision: str
    severity: str
    violation_codes: list[str] = Field(default_factory=list)
    reason: str | None = None
    integrity_hash: str | None = None
    prev_hash: str
    event_hash: str
    execution_status: str | None = None
    duration_ms: float | None = None
    environment: str = "DEVELOPMENT"
    payload: dict[str, Any] = Field(default_factory=dict)


class AuditLogResponse(BaseModel):
    """Paginated response schema for audit logs."""

    items: list[AuditLogItem]
    total: int
    limit: int
    offset: int


class AuditVerificationResponse(BaseModel):
    """Response schema for independent hash-chain verification."""

    valid: bool
    checked_count: int
    first_broken_sequence: int | None = None
    head_hash: str
    expected_head_sequence: int
    verified_at: datetime
    detail: str


def _derive_severity(event: AuditEvent) -> str:
    """Derive human-readable severity from event type and payload."""
    payload = event.payload or {}
    decision = str(payload.get("decision", "")).upper()
    if decision == GovernanceDecision.DENY.value or event.event_type in {
        "AUTH_ACCOUNT_LOCKED",
        "AUTH_LOGIN_FAILED",
    }:
        return "HIGH"
    if decision == GovernanceDecision.REQUIRE_APPROVAL.value or event.event_type in {
        "USER_ROLE_CHANGED",
        "USER_STATUS_CHANGED",
        "USER_SESSIONS_REVOKED",
        "INVITATION_REVOKED",
        "POLICY_DEACTIVATED",
    }:
        return "MEDIUM"
    return "LOW"


@router.get("/logs", response_model=AuditLogResponse)
async def list_audit_logs(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN, Role.SECURITY_ANALYST, Role.AUDITOR]))],
    event_type: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    actor_user_id: Annotated[uuid.UUID | None, Query()] = None,
    resource_type: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    resource_id: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
    decision: Annotated[GovernanceDecision | None, Query()] = None,
    severity: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    start_time: Annotated[datetime | None, Query()] = None,
    end_time: Annotated[datetime | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Any:
    """Retrieve tenant-scoped, hash-chained audit events with SQL-level filtering and pagination."""
    org_id = current_user.organization_id

    filters: list[Any] = [AuditEvent.organization_id == org_id]

    if event_type is not None:
        filters.append(AuditEvent.event_type == event_type.strip())
    if actor_user_id is not None:
        filters.append(AuditEvent.actor_user_id == actor_user_id)
    if resource_type is not None:
        filters.append(func.upper(AuditEvent.resource_type) == resource_type.strip().upper())
    if resource_id is not None:
        filters.append(AuditEvent.resource_id == resource_id.strip())
    if decision is not None:
        filters.append(AuditEvent.payload["decision"].as_string() == decision.value)
    if severity is not None:
        sev = severity.strip().upper()
        if sev == "HIGH":
            filters.append(
                or_(
                    AuditEvent.payload["decision"].as_string() == GovernanceDecision.DENY.value,
                    AuditEvent.event_type.in_(["AUTH_ACCOUNT_LOCKED", "AUTH_LOGIN_FAILED"]),
                )
            )
        elif sev == "MEDIUM":
            filters.append(
                or_(
                    AuditEvent.payload["decision"].as_string() == GovernanceDecision.REQUIRE_APPROVAL.value,
                    AuditEvent.event_type.in_(
                        [
                            "USER_ROLE_CHANGED",
                            "USER_STATUS_CHANGED",
                            "USER_SESSIONS_REVOKED",
                            "INVITATION_REVOKED",
                            "POLICY_DEACTIVATED",
                        ]
                    ),
                )
            )
        elif sev == "LOW":
            filters.append(
                ~or_(
                    AuditEvent.payload["decision"].as_string().in_(
                        [GovernanceDecision.DENY.value, GovernanceDecision.REQUIRE_APPROVAL.value]
                    ),
                    AuditEvent.event_type.in_(
                        [
                            "AUTH_ACCOUNT_LOCKED",
                            "AUTH_LOGIN_FAILED",
                            "USER_ROLE_CHANGED",
                            "USER_STATUS_CHANGED",
                            "USER_SESSIONS_REVOKED",
                            "INVITATION_REVOKED",
                            "POLICY_DEACTIVATED",
                        ]
                    ),
                )
            )
    if start_time is not None:
        filters.append(AuditEvent.occurred_at >= start_time)
    if end_time is not None:
        filters.append(AuditEvent.occurred_at <= end_time)
    if search is not None:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                AuditEvent.event_type.ilike(pattern),
                AuditEvent.actor_display.ilike(pattern),
                AuditEvent.resource_type.ilike(pattern),
                AuditEvent.resource_id.ilike(pattern),
                cast(AuditEvent.id, String).ilike(pattern),
            )
        )

    total_count = (await db.execute(select(func.count(AuditEvent.id)).where(*filters))).scalar() or 0

    stmt = (
        select(AuditEvent)
        .where(*filters)
        .order_by(AuditEvent.sequence_number.desc(), AuditEvent.occurred_at.desc())
        .limit(limit)
        .offset(offset)
    )
    events = (await db.execute(stmt)).scalars().all()

    items: list[AuditLogItem] = []
    for ev in events:
        payload = ev.payload or {}
        items.append(
            AuditLogItem(
                id=ev.id,
                sequence_number=ev.sequence_number,
                timestamp=ev.occurred_at,
                event_type=ev.event_type,
                actor=ev.actor_display or (str(ev.actor_user_id) if ev.actor_user_id else ev.actor_type.value),
                actor_role=str(payload.get("role")) if "role" in payload else ev.actor_type.value,
                actor_type=ev.actor_type.value,
                actor_user_id=ev.actor_user_id,
                resource_type=ev.resource_type,
                resource_id=ev.resource_id,
                resource_name=str(payload.get("name") or ev.resource_id or ev.resource_type),
                decision=str(payload.get("decision", ev.event_type)),
                severity=_derive_severity(ev),
                violation_codes=list(payload.get("violation_codes", [])),
                reason=payload.get("reason"),
                integrity_hash=ev.event_hash,
                prev_hash=ev.prev_hash,
                event_hash=ev.event_hash,
                execution_status=payload.get("execution_status"),
                duration_ms=None,
                environment=str(payload.get("environment", "DEVELOPMENT")),
                payload=payload,
            )
        )

    return AuditLogResponse(
        items=items,
        total=total_count,
        limit=limit,
        offset=offset,
    )


@router.get("/verify", response_model=AuditVerificationResponse)
async def verify_audit_chain(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN, Role.SECURITY_ANALYST, Role.AUDITOR]))],
) -> AuditVerificationResponse:
    """Verify hash-chain integrity for the authenticated user's organization."""
    res = await audit_service.verify_chain(db, current_user.organization_id)
    return AuditVerificationResponse(
        valid=res.valid,
        checked_count=res.checked_count,
        first_broken_sequence=res.first_broken_sequence,
        head_hash=res.head_hash,
        expected_head_sequence=res.expected_head_sequence,
        verified_at=res.verified_at,
        detail=res.detail,
    )
