"""Integration tests for Organization API endpoint and UUID serialization."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import create_access_token, get_password_hash
from app.users.models import Organization, OrganizationStatus, Role, User, UserStatus


@pytest.mark.asyncio
async def test_get_my_organization_uuid_serialization(client: AsyncClient, db_session: AsyncSession) -> None:
    """Verify GET /api/v1/organizations/my successfully serializes UUID id to valid string."""
    uid = uuid.uuid4().hex[:8]
    org = Organization(
        name=f"Test Org {uid}",
        slug=f"test-org-{uid}",
        status=OrganizationStatus.ACTIVE,
    )
    db_session.add(org)
    await db_session.flush()

    user = User(
        organization_id=org.id,
        email=f"org_test_{uid}@example.com",
        display_name=f"Org User {uid}",
        password_hash=get_password_hash("ValidPass123!"),
        role=Role.ADMIN,
        status=UserStatus.ACTIVE,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()

    token = create_access_token(subject=str(user.id))

    # Invoke GET /api/v1/organizations/my
    res = await client.get(
        "/api/v1/organizations/my",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert res.status_code == 200, f"Expected 200 OK, got {res.status_code}: {res.text}"
    data = res.json()

    # Assert UUID string representation
    assert data["id"] == str(org.id)
    assert uuid.UUID(data["id"]) == org.id
    assert data["name"] == org.name
    assert data["slug"] == org.slug
    assert data["status"].lower() == "active"


@pytest.mark.asyncio
async def test_get_my_organization_unauthorized(client: AsyncClient) -> None:
    """Verify unauthenticated requests to /organizations/my are rejected."""
    res = await client.get("/api/v1/organizations/my")
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_organization_all_five_roles(client: AsyncClient, db_session: AsyncSession) -> None:
    """Verify all five canonical roles can retrieve their organization with UUID serialization."""
    uid = uuid.uuid4().hex[:8]
    org = Organization(
        name=f"Five Role Org {uid}",
        slug=f"five-role-org-{uid}",
        status=OrganizationStatus.ACTIVE,
    )
    db_session.add(org)
    await db_session.flush()

    for role in [Role.ADMIN, Role.SECURITY_ANALYST, Role.AUDITOR, Role.AGENT_OPERATOR, Role.VIEWER]:
        role_user = User(
            organization_id=org.id,
            email=f"{role.value.lower()}_{uid}@example.com",
            display_name=f"User {role.value}",
            password_hash=get_password_hash("ValidPass123!"),
            role=role,
            status=UserStatus.ACTIVE,
            is_verified=True,
        )
        db_session.add(role_user)
        await db_session.commit()

        token = create_access_token(subject=str(role_user.id))
        res = await client.get(
            "/api/v1/organizations/my",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["id"] == str(org.id)
        assert data["name"] == org.name


@pytest.mark.asyncio
async def test_unverified_ordinary_user_login_rejection(client: AsyncClient, db_session: AsyncSession) -> None:
    """Verify unverified user account is rejected at login with HTTP 401 and specific error message."""
    uid = uuid.uuid4().hex[:8]
    org = Organization(
        name=f"Unverified Org {uid}",
        slug=f"unverified-org-{uid}",
        status=OrganizationStatus.ACTIVE,
    )
    db_session.add(org)
    await db_session.flush()

    unverified_user = User(
        organization_id=org.id,
        email=f"unverified_{uid}@example.com",
        display_name=f"Unverified User {uid}",
        password_hash=get_password_hash("ValidPass123!"),
        role=Role.VIEWER,
        status=UserStatus.ACTIVE,
        is_verified=False,
    )
    db_session.add(unverified_user)
    await db_session.commit()

    # Attempt login with valid password but unverified email
    login_res = await client.post(
        "/api/v1/auth/login",
        data={"username": unverified_user.email, "password": "ValidPass123!"},
    )
    assert login_res.status_code == 401
    assert "Account email is not verified" in login_res.json()["detail"]


@pytest.mark.asyncio
async def test_verified_seeded_admin_login(client: AsyncClient, db_session: AsyncSession) -> None:
    """Verify pre-seeded admin account logs in successfully and receives valid tokens."""
    # Ensure seeded admin exists and is verified
    from sqlalchemy import select
    res = await db_session.execute(select(User).where(User.email == "admin@veridex.internal"))
    admin_user = res.scalar_one_or_none()

    if not admin_user:
        org = Organization(
            name="Veridex Enterprise Tenant",
            slug="veridex-enterprise",
            status=OrganizationStatus.ACTIVE,
        )
        db_session.add(org)
        await db_session.flush()
        admin_user = User(
            organization_id=org.id,
            email="admin@veridex.internal",
            display_name="System Administrator",
            password_hash=get_password_hash("AdminPass123!"),
            role=Role.ADMIN,
            status=UserStatus.ACTIVE,
            is_verified=True,
        )
        db_session.add(admin_user)
        await db_session.commit()

    assert admin_user.is_verified is True

    # Test login with seeded Admin credentials
    login_res = await client.post(
        "/api/v1/auth/login",
        data={"username": "admin@veridex.internal", "password": "AdminPass123!"},
    )
    assert login_res.status_code == 200
    token_data = login_res.json()
    assert "access_token" in token_data

    # Use token to call /organizations/my
    org_res = await client.get(
        "/api/v1/organizations/my",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert org_res.status_code == 200
    assert org_res.json()["name"] == "Veridex Enterprise Tenant"
