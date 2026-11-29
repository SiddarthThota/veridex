"""Integration and RBAC tests for Audit Logging API."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.users.models import Organization, OrganizationStatus, Role, User, UserStatus


async def _create_user(db: AsyncSession, org_id: uuid.UUID, role: Role) -> User:
    from app.auth.security import get_password_hash

    uid = uuid.uuid4()
    user = User(
        organization_id=org_id,
        email=f"audit-{role.value.lower()}-{uid}@example.com",
        display_name=f"{role.value} User",
        password_hash=get_password_hash("Password123!"),
        role=role,
        status=UserStatus.ACTIVE,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _get_auth_header(client: AsyncClient, user: User) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        data={"username": user.email, "password": "Password123!"},
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_audit_logs_rbac_and_querying(client: AsyncClient, db_session: AsyncSession) -> None:
    """Verify ADMIN, SECURITY_ANALYST, and AUDITOR can access audit logs; VIEWER and AGENT_OPERATOR are denied."""
    uid = uuid.uuid4()
    org = Organization(name=f"Org {uid}", slug=f"org-{uid}", status=OrganizationStatus.ACTIVE)
    db_session.add(org)
    await db_session.commit()
    await db_session.refresh(org)

    admin = await _create_user(db_session, org.id, Role.ADMIN)
    analyst = await _create_user(db_session, org.id, Role.SECURITY_ANALYST)
    auditor = await _create_user(db_session, org.id, Role.AUDITOR)
    operator = await _create_user(db_session, org.id, Role.AGENT_OPERATOR)
    viewer = await _create_user(db_session, org.id, Role.VIEWER)

    admin_headers = await _get_auth_header(client, admin)
    analyst_headers = await _get_auth_header(client, analyst)
    auditor_headers = await _get_auth_header(client, auditor)
    operator_headers = await _get_auth_header(client, operator)
    viewer_headers = await _get_auth_header(client, viewer)

    # 1. ADMIN, SECURITY_ANALYST, AUDITOR can query logs (200 OK)
    resp = await client.get("/api/v1/audit/logs", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data

    resp = await client.get("/api/v1/audit/logs", headers=analyst_headers)
    assert resp.status_code == 200

    resp = await client.get("/api/v1/audit/logs", headers=auditor_headers)
    assert resp.status_code == 200

    # 2. AGENT_OPERATOR and VIEWER are forbidden (403 Forbidden)
    resp = await client.get("/api/v1/audit/logs", headers=operator_headers)
    assert resp.status_code == 403

    resp = await client.get("/api/v1/audit/logs", headers=viewer_headers)
    assert resp.status_code == 403
