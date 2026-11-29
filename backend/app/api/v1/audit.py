"""Audit log querying API routes."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.deps import RequireRole
from app.database.session import get_db
from app.governance.models import GovernanceDecision, ToolRequest
from app.users.models import Role, User

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditLogItem(BaseModel):
    """Schema for a unified audit event."""

    id: uuid.UUID
    timestamp: datetime
    event_type: str
    actor: str
    actor_role: str | None = None
    resource_type: str
    resource_name: str
    decision: str
    severity: str
    violation_codes: list[str] = Field(default_factory=list)
    reason: str | None = None
    integrity_hash: str | None = None
    execution_status: str | None = None
    duration_ms: float | None = None
    environment: str = "DEVELOPMENT"


class AuditLogResponse(BaseModel):
    """Paginated response schema for audit logs."""

    items: list[AuditLogItem]
    total: int
    limit: int
    offset: int


@router.get("/logs", response_model=AuditLogResponse)
async def list_audit_logs(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN, Role.SECURITY_ANALYST, Role.AUDITOR]))],
    decision: Annotated[GovernanceDecision | None, Query()] = None,
    severity: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    start_time: Annotated[datetime | None, Query()] = None,
    end_time: Annotated[datetime | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Any:
    """Retrieve cryptographically verifiable audit logs for the organization."""
    org_id = current_user.organization_id

    # Base query on ToolRequest with agent, tool, execution, and risk assessment pre-loaded
    stmt = (
        select(ToolRequest)
        .where(ToolRequest.organization_id == org_id)
        .options(
            selectinload(ToolRequest.agent),
            selectinload(ToolRequest.tool),
            selectinload(ToolRequest.execution),
            selectinload(ToolRequest.risk_assessment),
        )
    )

    if decision is not None:
        stmt = stmt.where(ToolRequest.decision == decision)

    if start_time is not None:
        stmt = stmt.where(ToolRequest.evaluated_at >= start_time)

    if end_time is not None:
        stmt = stmt.where(ToolRequest.evaluated_at <= end_time)

    # Count total matching
    count_stmt = select(func.count(ToolRequest.id)).where(ToolRequest.organization_id == org_id)
    if decision is not None:
        count_stmt = count_stmt.where(ToolRequest.decision == decision)
    if start_time is not None:
        count_stmt = count_stmt.where(ToolRequest.evaluated_at >= start_time)
    if end_time is not None:
        count_stmt = count_stmt.where(ToolRequest.evaluated_at <= end_time)

    total_count = (await db.execute(count_stmt)).scalar() or 0

    # Paginate and order by evaluated_at desc
    stmt = stmt.order_by(ToolRequest.evaluated_at.desc()).limit(limit).offset(offset)
    requests = (await db.execute(stmt)).scalars().all()

    items: list[AuditLogItem] = []
    for req in requests:
        agent_name = req.agent.name if req.agent else "Unknown Agent"
        tool_name = req.tool.name if req.tool else "Unknown Tool"

        # Search filter in-memory if search parameter is given
        if search:
            q = search.lower()
            if q not in agent_name.lower() and q not in tool_name.lower() and q not in str(req.id):
                continue

        # Determine severity from risk assessment or decision
        log_severity = "LOW"
        if req.risk_assessment:
            log_severity = str(req.risk_assessment.risk_level)
        elif req.decision == GovernanceDecision.DENY:
            log_severity = "HIGH"
        elif req.decision == GovernanceDecision.REQUIRE_APPROVAL:
            log_severity = "MEDIUM"

        if severity and log_severity.upper() != severity.upper():
            continue

        exec_status = str(req.execution.status) if req.execution else None
        duration = req.evaluation_duration_ms

        items.append(
            AuditLogItem(
                id=req.id,
                timestamp=req.evaluated_at,
                event_type="GOVERNANCE_EVALUATION",
                actor=agent_name,
                actor_role="AGENT",
                resource_type="TOOL",
                resource_name=tool_name,
                decision=str(req.decision),
                severity=log_severity,
                violation_codes=req.violation_codes or [],
                reason=req.reason,
                integrity_hash=req.arguments_hash,
                execution_status=exec_status,
                duration_ms=duration,
                environment=req.environment,
            )
        )

    return AuditLogResponse(
        items=items,
        total=total_count,
        limit=limit,
        offset=offset,
    )
