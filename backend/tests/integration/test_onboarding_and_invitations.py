"""Comprehensive integration tests for Individual & Organization Onboarding,
Database-backed Invitations Lifecycle, Existing User Conflict Handling, and QA Seed Protection.
"""

import os
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import get_password_hash, hash_invitation_token
from app.common.config import get_settings
from app.common.email import MockEmailProvider, email_service
from app.common.redis import get_redis_client
from app.users.models import (
    Invitation,
    InvitationStatus,
    Organization,
    OrganizationStatus,
    Role,
    User,
    UserStatus,
)


@pytest_asyncio.fixture
async def mock_email() -> AsyncGenerator[MockEmailProvider, None]:
    """Provide a mock email provider to verify email dispatches."""
    provider = MockEmailProvider()
    email_service.set_provider(provider)
    yield provider
    provider.clear()


@pytest_asyncio.fixture
async def redis() -> Redis:
    """Provide connected Redis client."""
    return await get_redis_client()


async def _create_org_and_admin(
    db: AsyncSession, name: str = "GovernanceCorp"
) -> tuple[Organization, User]:
    """Helper to create an isolated organization and verified ADMIN user."""
    uid = uuid.uuid4().hex[:8]
    org = Organization(name=f"{name} {uid}", slug=f"org-{uid}", status=OrganizationStatus.ACTIVE)
    db.add(org)
    await db.commit()
    await db.refresh(org)

    admin = User(
        organization_id=org.id,
        email=f"admin_{uid}@example.com",
        display_name=f"Admin {uid}",
        password_hash=get_password_hash("AdminPass123!"),
        role=Role.ADMIN,
        status=UserStatus.ACTIVE,
        is_verified=True,
    )
    db.add(admin)
    await db.commit()
    await db.refresh(admin)
    return org, admin


async def _login_and_get_token(client: AsyncClient, email: str, password: str = "AdminPass123!") -> str:
    """Helper to log in and retrieve access token."""
    resp = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    return resp.json()["access_token"]


# ==============================================================================
# WORKSTREAM A: INDIVIDUAL ONBOARDING & PERSONAL WORKSPACE CREATION
# ==============================================================================


@pytest.mark.asyncio
async def test_individual_registration_creates_personal_workspace_with_admin_role(
    client: AsyncClient,
    db_session: AsyncSession,
    mock_email: MockEmailProvider,
) -> None:
    """Self-signup without invitation creates a dedicated personal workspace where creator is ADMIN."""
    uid = uuid.uuid4().hex[:8]
    email = f"solo_{uid}@solocorp.io"
    display_name = f"Solo Founder {uid}"

    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": display_name,
            "password": "SecurePassword123!",
            "password_confirm": "SecurePassword123!",
        },
    )
    assert reg_resp.status_code == 201
    user_data = reg_resp.json()

    # 1. Creator is assigned Role.ADMIN
    assert user_data["role"] == "ADMIN"
    assert user_data["email"] == email
    assert user_data["display_name"] == display_name
    assert user_data["is_verified"] is False

    # 2. Dedicated personal workspace is created and bound
    org_id = uuid.UUID(user_data["organization_id"])
    org = await db_session.get(Organization, org_id)
    assert org is not None
    assert f"{display_name}'s Workspace" == org.name
    assert org.slug.startswith("solo-founder")

    # 3. Verification email dispatched
    verify_msg = mock_email.get_last_message_for(email)
    assert verify_msg is not None
    assert "Verify" in verify_msg.subject


@pytest.mark.asyncio
async def test_individual_registration_with_custom_workspace_name(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Self-signup with custom organization_name uses the custom name for workspace creation."""
    uid = uuid.uuid4().hex[:8]
    email = f"lead_{uid}@customlabs.io"
    custom_org = f"Custom Labs {uid}"

    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": "Lab Lead",
            "organization_name": custom_org,
            "password": "SecurePassword123!",
            "password_confirm": "SecurePassword123!",
        },
    )
    assert reg_resp.status_code == 201
    user_data = reg_resp.json()
    assert user_data["role"] == "ADMIN"

    org_id = uuid.UUID(user_data["organization_id"])
    org = await db_session.get(Organization, org_id)
    assert org is not None
    assert org.name == custom_org


# ==============================================================================
# WORKSTREAM B: PRODUCTION QA SEED REFUSAL GUARD
# ==============================================================================


@pytest.mark.asyncio
async def test_seed_qa_data_refuses_execution_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_qa_data.py must immediately abort with RuntimeError when run in production."""
    from scripts.seed_qa_data import seed_data

    monkeypatch.setenv("VERIDEX_ENVIRONMENT", "production")
    # Also patch settings
    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")

    with pytest.raises(RuntimeError, match="Refusing to seed QA accounts in production"):
        await seed_data()


# ==============================================================================
# WORKSTREAM C & D: PERSISTENT INVITATION LIFECYCLE & ROLE ENFORCEMENT
# ==============================================================================


@pytest.mark.asyncio
async def test_persistent_invitation_creation_and_public_verification(
    client: AsyncClient,
    db_session: AsyncSession,
    mock_email: MockEmailProvider,
) -> None:
    """Admin creates persistent invitation; token can be verified publicly before registration."""
    org, admin = await _create_org_and_admin(db_session, "SecureHQ")
    admin_token = await _login_and_get_token(client, admin.email)

    invitee_email = f"auditor_{uuid.uuid4().hex[:8]}@example.com"

    # 1. Dispatch invitation
    invite_resp = await client.post(
        "/api/v1/users/invite",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"email": invitee_email, "role": "AUDITOR"},
    )
    assert invite_resp.status_code == 201
    invite_data = invite_resp.json()
    raw_token = invite_data["invitation_token"]
    assert invite_data["status"] == "PENDING"
    assert invite_data["role"] == "AUDITOR"

    # 2. Verify database persistence & hashing
    token_hash = hash_invitation_token(raw_token)
    stmt = select(Invitation).where(Invitation.token_hash == token_hash)
    inv_row = (await db_session.execute(stmt)).scalar_one_or_none()
    assert inv_row is not None
    assert inv_row.email == invitee_email
    assert inv_row.role == Role.AUDITOR
    assert inv_row.status == InvitationStatus.PENDING

    # 3. Public token verification endpoint
    pub_resp = await client.get(f"/api/v1/auth/invitations/{raw_token}")
    assert pub_resp.status_code == 200
    pub_data = pub_resp.json()
    assert pub_data["valid"] is True
    assert pub_data["email"] == invitee_email
    assert pub_data["role"] == "AUDITOR"
    assert pub_data["organization_name"] == org.name


@pytest.mark.asyncio
async def test_invitation_acceptance_binds_org_and_enforces_server_side_role(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Invitee registration binds to inviting org and strictly adopts invitation role, ignoring client tampering."""
    org, admin = await _create_org_and_admin(db_session, "StrictCorp")
    admin_token = await _login_and_get_token(client, admin.email)

    invitee_email = f"operator_{uuid.uuid4().hex[:8]}@example.com"

    # Admin invites as AGENT_OPERATOR
    invite_resp = await client.post(
        "/api/v1/users/invite",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"email": invitee_email, "role": "AGENT_OPERATOR"},
    )
    raw_token = invite_resp.json()["invitation_token"]

    # Invitee registers, attempting to specify a different organization_name
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": invitee_email,
            "display_name": "Agent Operator Dave",
            "password": "SecurePassword123!",
            "password_confirm": "SecurePassword123!",
            "organization_name": "Hacker Rogue Org",
            "invitation_token": raw_token,
        },
    )
    assert reg_resp.status_code == 201
    user_data = reg_resp.json()

    # Enforces AGENT_OPERATOR role and inviting organization
    assert user_data["role"] == "AGENT_OPERATOR"
    assert user_data["organization_id"] == str(org.id)

    # Database invitation is now ACCEPTED
    token_hash = hash_invitation_token(raw_token)
    stmt = select(Invitation).where(Invitation.token_hash == token_hash)
    inv_row = (await db_session.execute(stmt)).scalar_one_or_none()
    assert inv_row is not None
    assert inv_row.status == InvitationStatus.ACCEPTED

    # Token cannot be re-used
    reuse_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"another_{uuid.uuid4().hex[:8]}@example.com",
            "display_name": "Imposter",
            "password": "SecurePassword123!",
            "password_confirm": "SecurePassword123!",
            "invitation_token": raw_token,
        },
    )
    assert reuse_resp.status_code == 400


@pytest.mark.asyncio
async def test_invitation_list_revoke_and_resend_lifecycle(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Admin can list, revoke, and resend organization invitations."""
    org, admin = await _create_org_and_admin(db_session, "LifecycleCorp")
    admin_token = await _login_and_get_token(client, admin.email)

    invitee_email = f"analyst_{uuid.uuid4().hex[:8]}@example.com"

    # 1. Create invitation
    create_resp = await client.post(
        "/api/v1/users/invite",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"email": invitee_email, "role": "SECURITY_ANALYST"},
    )
    assert create_resp.status_code == 201
    inv_id = create_resp.json()["id"]
    orig_token = create_resp.json()["invitation_token"]

    # 2. List invitations
    list_resp = await client.get(
        "/api/v1/users/invitations",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert list_resp.status_code == 200
    list_data = list_resp.json()
    assert list_data["total"] >= 1
    found = any(item["id"] == inv_id for item in list_data["items"])
    assert found

    # 3. Revoke invitation
    revoke_resp = await client.delete(
        f"/api/v1/users/invitations/{inv_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert revoke_resp.status_code == 200

    # Public verification of revoked invitation returns valid=False
    pub_resp = await client.get(f"/api/v1/auth/invitations/{orig_token}")
    assert pub_resp.json()["valid"] is False
    assert "revoked" in pub_resp.json()["reason"].lower()

    # 4. Resend invitation (rotates token and reactivates as PENDING)
    resend_resp = await client.post(
        f"/api/v1/users/invitations/{inv_id}/resend",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resend_resp.status_code == 200
    resend_data = resend_resp.json()
    new_token = resend_data["invitation_token"]
    assert new_token != orig_token
    assert resend_data["status"] == "PENDING"

    # Public verification of new token returns valid=True
    new_pub_resp = await client.get(f"/api/v1/auth/invitations/{new_token}")
    assert new_pub_resp.json()["valid"] is True


# ==============================================================================
# WORKSTREAM E: SAME-ORG VS CROSS-ORG CONFLICT MESSAGING
# ==============================================================================


@pytest.mark.asyncio
async def test_invitation_conflicts_for_existing_same_org_and_cross_org_users(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Inviting existing users returns distinct HTTP 409 conflict messages for same-org vs cross-org."""
    org1, admin1 = await _create_org_and_admin(db_session, "AlphaCorp")
    org2, admin2 = await _create_org_and_admin(db_session, "BetaCorp")

    token1 = await _login_and_get_token(client, admin1.email)

    # 1. Create a user inside AlphaCorp (same org as admin1)
    same_org_email = f"member_{uuid.uuid4().hex[:8]}@alphacorp.io"
    user_same = User(
        organization_id=org1.id,
        email=same_org_email,
        display_name="Alpha Member",
        password_hash=get_password_hash("Password123!"),
        role=Role.VIEWER,
        status=UserStatus.ACTIVE,
        is_verified=True,
    )
    db_session.add(user_same)

    # 2. Create a user inside BetaCorp (different org from admin1)
    cross_org_email = f"member_{uuid.uuid4().hex[:8]}@betacorp.io"
    user_cross = User(
        organization_id=org2.id,
        email=cross_org_email,
        display_name="Beta Member",
        password_hash=get_password_hash("Password123!"),
        role=Role.VIEWER,
        status=UserStatus.ACTIVE,
        is_verified=True,
    )
    db_session.add(user_cross)
    await db_session.commit()

    # 3. Admin1 invites same-org email -> 409 "already a member of your organization"
    same_resp = await client.post(
        "/api/v1/users/invite",
        headers={"Authorization": f"Bearer {token1}"},
        json={"email": same_org_email, "role": "AUDITOR"},
    )
    assert same_resp.status_code == 409
    assert "already a member of your organization" in same_resp.json()["detail"].lower()

    # 4. Admin1 invites cross-org email -> 409 "already registered to another organization"
    cross_resp = await client.post(
        "/api/v1/users/invite",
        headers={"Authorization": f"Bearer {token1}"},
        json={"email": cross_org_email, "role": "AUDITOR"},
    )
    assert cross_resp.status_code == 409
    assert "already registered to another organization" in cross_resp.json()["detail"].lower()
