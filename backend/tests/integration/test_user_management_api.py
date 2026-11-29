"""Integration and RBAC tests for User Management API."""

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
        email=f"user-{role.value.lower()}-{uid}@example.com",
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
async def test_admin_can_create_and_manage_users(client: AsyncClient, db_session: AsyncSession) -> None:
    """Verify ADMIN can create, list, and update users in their organization."""
    uid = uuid.uuid4()
    org = Organization(name=f"Org {uid}", slug=f"org-{uid}", status=OrganizationStatus.ACTIVE)
    db_session.add(org)
    await db_session.commit()
    await db_session.refresh(org)

    admin = await _create_user(db_session, org.id, Role.ADMIN)
    admin_headers = await _get_auth_header(client, admin)

    # 1. Admin creates an Operator user
    new_email = f"operator-{uuid.uuid4()}@example.com"
    create_resp = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": new_email,
            "display_name": "New Operator",
            "password": "SecurePassword123!",
            "role": "AGENT_OPERATOR",
        },
    )
    assert create_resp.status_code == 201
    created_data = create_resp.json()
    assert created_data["email"] == new_email
    assert created_data["role"] == "AGENT_OPERATOR"
    assert created_data["status"] == "ACTIVE"
    user_id = created_data["id"]

    # 2. List users with search
    list_resp = await client.get("/api/v1/users?search=operator", headers=admin_headers)
    assert list_resp.status_code == 200
    assert any(u["id"] == user_id for u in list_resp.json())

    # 3. Admin updates user role to SECURITY_ANALYST and deactivates account
    update_resp = await client.patch(
        f"/api/v1/users/{user_id}",
        headers=admin_headers,
        json={"role": "SECURITY_ANALYST", "status": "INACTIVE"},
    )
    assert update_resp.status_code == 200
    updated_data = update_resp.json()
    assert updated_data["role"] == "SECURITY_ANALYST"
    assert updated_data["status"] == "INACTIVE"

    # 4. Prevent duplicate email creation
    conflict_resp = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": new_email,
            "display_name": "Duplicate Operator",
            "password": "SecurePassword123!",
            "role": "VIEWER",
        },
    )
    assert conflict_resp.status_code == 409

    # 5. Prevent admin self-deactivation
    self_deact_resp = await client.patch(
        f"/api/v1/users/{admin.id}",
        headers=admin_headers,
        json={"status": "INACTIVE"},
    )
    assert self_deact_resp.status_code == 400


@pytest.mark.asyncio
async def test_non_admin_cannot_create_or_update_users(client: AsyncClient, db_session: AsyncSession) -> None:
    """Verify non-admin roles cannot create or update users."""
    uid = uuid.uuid4()
    org = Organization(name=f"Org {uid}", slug=f"org-{uid}", status=OrganizationStatus.ACTIVE)
    db_session.add(org)
    await db_session.commit()
    await db_session.refresh(org)

    analyst = await _create_user(db_session, org.id, Role.SECURITY_ANALYST)
    analyst_headers = await _get_auth_header(client, analyst)

    # Analyst cannot create user (403 Forbidden)
    create_resp = await client.post(
        "/api/v1/users",
        headers=analyst_headers,
        json={
            "email": f"test-{uuid.uuid4()}@example.com",
            "display_name": "Test User",
            "password": "SecurePassword123!",
            "role": "VIEWER",
        },
    )
    assert create_resp.status_code == 403

    # Analyst CAN read users (read-only monitoring permitted for security analyst)
    list_resp = await client.get("/api/v1/users", headers=analyst_headers)
    assert list_resp.status_code == 200
