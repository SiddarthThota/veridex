"""Consolidated Invitation Lifecycle Security Test Suite for VERIDEX v0.9.8.

Verifies all 12 invitation lifecycle security scenarios:
- Case 1: Duplicate pending invitation prevention
- Case 2: Accepted invitation token replay protection
- Case 3: Expired invitation rejection & state transition
- Case 4: Invitation resend and cryptographic token rotation
- Case 5: Old token invalidation after resend
- Case 6: Existing same-organization user conflict
- Case 7: Existing cross-organization user conflict
- Case 8: Client-side role manipulation prevention
- Case 9: Client-side organization manipulation prevention
- Case 10: Concurrent invitation acceptance (real PostgreSQL row locking)
- Case 11: Revoked invitation acceptance prevention
- Case 12: Invalid lifecycle state transitions & immutability
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import get_password_hash, hash_invitation_token
from app.common.config import get_settings
from app.users.models import (
    Invitation,
    InvitationStatus,
    Organization,
    OrganizationStatus,
    Role,
    User,
    UserStatus,
)
from tests.conftest import validate_test_database_safety

# ==============================================================================
# TEST FIXTURES & ISOLATED GENERATORS
# ==============================================================================


@pytest_asyncio.fixture(autouse=True)
async def verify_test_database_safety_before_each_test(db_session: AsyncSession) -> None:
    """Pre-flight check before EVERY test: ensure connection is strictly to veridex_test."""
    settings = get_settings()
    validate_test_database_safety(settings.database_url, settings.environment)
    res = await db_session.execute(text("SELECT current_database();"))
    connected_db = res.scalar()
    assert connected_db == "veridex_test", (
        f"CRITICAL SAFETY VIOLATION: Expected 'veridex_test', but connected to '{connected_db}'!"
    )


async def _create_test_org_and_admin(
    db: AsyncSession, prefix: str = "SecOrg"
) -> tuple[Organization, User]:
    """Create an isolated organization and verified ADMIN user inside veridex_test."""
    uid = uuid.uuid4().hex[:8]
    org = Organization(
        name=f"{prefix} {uid}",
        slug=f"org-{uid}",
        status=OrganizationStatus.ACTIVE,
    )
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


async def _login_and_get_token(client: AsyncClient, email: str, password: str = "AdminPass123!") -> str:  # noqa: S107
    """Authenticate and obtain JWT bearer access token."""
    resp = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    return str(resp.json()["access_token"])


async def _cleanup_org(db: AsyncSession, org_id: uuid.UUID) -> None:
    """Clean up test organization and cascaded entities in veridex_test."""
    org = await db.get(Organization, org_id)
    if org:
        await db.delete(org)
        await db.commit()


# ==============================================================================
# CASE 1: DUPLICATE PENDING INVITATION PREVENTION
# ==============================================================================


@pytest.mark.asyncio
async def test_case_1_duplicate_pending_invitation_prevention(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Second pending invitation for the same organization and email is rejected with 409 Conflict."""
    org, admin = await _create_test_org_and_admin(db_session, "DupCheck")
    token = await _login_and_get_token(client, admin.email)
    target_email = f"operator_{uuid.uuid4().hex[:8]}@example.com"

    try:
        # 1. First invitation creation succeeds
        resp1 = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": target_email, "role": "AGENT_OPERATOR"},
        )
        assert resp1.status_code == 201
        inv1_data = resp1.json()
        assert inv1_data["status"] == "PENDING"
        raw_token1 = inv1_data["invitation_token"]

        # 2. Second invitation for same email in same org is rejected with 409 Conflict
        resp2 = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": target_email, "role": "AGENT_OPERATOR"},
        )
        assert resp2.status_code == 409
        err_detail = resp2.json()["detail"].lower()
        assert "active invitation for this email already exists" in err_detail

        # 3. Database State Assertion: exactly 1 PENDING invitation row exists
        stmt = select(Invitation).where(
            Invitation.organization_id == org.id,
            Invitation.email == target_email,
        )
        rows = (await db_session.execute(stmt)).scalars().all()
        assert len(rows) == 1
        assert rows[0].status == InvitationStatus.PENDING
        assert rows[0].token_hash == hash_invitation_token(raw_token1)

    finally:
        await _cleanup_org(db_session, org.id)


# ==============================================================================
# CASE 2: ACCEPTED INVITATION TOKEN REPLAY PROTECTION
# ==============================================================================


@pytest.mark.asyncio
async def test_case_2_accepted_invitation_token_replay_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """An accepted invitation token cannot be reused for a second registration."""
    org, admin = await _create_test_org_and_admin(db_session, "ReplayCheck")
    token = await _login_and_get_token(client, admin.email)
    invitee_email = f"invitee_{uuid.uuid4().hex[:8]}@example.com"

    try:
        # 1. Create and accept invitation
        invite_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": invitee_email, "role": "SECURITY_ANALYST"},
        )
        assert invite_resp.status_code == 201
        raw_token = invite_resp.json()["invitation_token"]

        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": invitee_email,
                "display_name": "Valid User",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "invitation_token": raw_token,
            },
        )
        assert reg_resp.status_code == 201
        assert "id" in reg_resp.json()

        # 2. Database verification: status is ACCEPTED
        stmt = select(Invitation).where(Invitation.token_hash == hash_invitation_token(raw_token))
        inv_row = (await db_session.execute(stmt)).scalar_one_or_none()
        assert inv_row is not None
        assert inv_row.status == InvitationStatus.ACCEPTED

        # 3. Public verification of accepted token returns valid=False
        verify_resp = await client.get(f"/api/v1/auth/invitations/{raw_token}")
        assert verify_resp.status_code == 200
        verify_data = verify_resp.json()
        assert verify_data["valid"] is False
        assert "already been accepted" in verify_data["reason"].lower()

        # 4. Replay attempt using same token with different email is rejected
        imposter_email = f"imposter_{uuid.uuid4().hex[:8]}@example.com"
        replay_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": imposter_email,
                "display_name": "Imposter",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "invitation_token": raw_token,
            },
        )
        assert replay_resp.status_code == 400
        assert "already-used invitation token" in replay_resp.json()["detail"].lower()

        # 5. Database State Assertion: no imposter user created
        imp_user = (await db_session.execute(select(User).where(User.email == imposter_email))).scalar_one_or_none()
        assert imp_user is None

    finally:
        await _cleanup_org(db_session, org.id)


# ==============================================================================
# CASE 3: EXPIRED INVITATION REJECTION
# ==============================================================================


@pytest.mark.asyncio
async def test_case_3_expired_invitation_rejection(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """An invitation past its expiration timestamp is rejected and transitions to EXPIRED."""
    org, admin = await _create_test_org_and_admin(db_session, "ExpireCheck")
    token = await _login_and_get_token(client, admin.email)
    invitee_email = f"expired_{uuid.uuid4().hex[:8]}@example.com"

    try:
        # 1. Create invitation
        invite_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": invitee_email, "role": "AUDITOR"},
        )
        assert invite_resp.status_code == 201
        raw_token = invite_resp.json()["invitation_token"]
        inv_id = invite_resp.json()["id"]

        # 2. Backdate expires_at in the database to simulate expiration
        past_time = datetime.now(UTC) - timedelta(hours=2)
        inv = await db_session.get(Invitation, uuid.UUID(inv_id))
        assert inv is not None
        inv.expires_at = past_time
        await db_session.commit()

        # 3. Public verification rejects the expired invitation
        verify_resp = await client.get(f"/api/v1/auth/invitations/{raw_token}")
        assert verify_resp.status_code == 200
        verify_data = verify_resp.json()
        assert verify_data["valid"] is False
        assert "expired" in verify_data["reason"].lower()

        # 4. Registration using expired token is rejected with 400
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": invitee_email,
                "display_name": "Late User",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "invitation_token": raw_token,
            },
        )
        assert reg_resp.status_code == 400
        assert "expired" in reg_resp.json()["detail"].lower()

        # 5. Database State Assertion: invitation status is updated to EXPIRED, no user exists
        await db_session.refresh(inv)
        assert inv.status == InvitationStatus.EXPIRED

        user_row = (await db_session.execute(select(User).where(User.email == invitee_email))).scalar_one_or_none()
        assert user_row is None

    finally:
        await _cleanup_org(db_session, org.id)


# ==============================================================================
# CASE 4: INVITATION RESEND AND TOKEN ROTATION
# ==============================================================================


@pytest.mark.asyncio
async def test_case_4_invitation_resend_and_token_rotation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Resending rotates the token hash, resets status to PENDING, and extends expiration."""
    org, admin = await _create_test_org_and_admin(db_session, "ResendCheck")
    token = await _login_and_get_token(client, admin.email)
    invitee_email = f"resend_{uuid.uuid4().hex[:8]}@example.com"

    try:
        # 1. Create invitation
        create_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": invitee_email, "role": "AGENT_OPERATOR"},
        )
        assert create_resp.status_code == 201
        inv_id = create_resp.json()["id"]
        orig_token = create_resp.json()["invitation_token"]
        orig_hash = hash_invitation_token(orig_token)

        # 2. Resend invitation
        resend_resp = await client.post(
            f"/api/v1/users/invitations/{inv_id}/resend",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resend_resp.status_code == 200
        resend_data = resend_resp.json()
        new_token = resend_data["invitation_token"]

        # 3. Assertions on rotation
        assert new_token != orig_token
        assert resend_data["status"] == "PENDING"
        new_hash = hash_invitation_token(new_token)
        assert new_hash != orig_hash

        # 4. Database State Assertion: token_hash rotated, raw token not stored
        inv = await db_session.get(Invitation, uuid.UUID(inv_id))
        assert inv is not None
        assert inv.token_hash == new_hash
        assert orig_token not in inv.token_hash
        assert new_token not in inv.token_hash
        assert inv.status == InvitationStatus.PENDING

    finally:
        await _cleanup_org(db_session, org.id)


# ==============================================================================
# CASE 5: OLD TOKEN INVALIDATION AFTER RESEND
# ==============================================================================


@pytest.mark.asyncio
async def test_case_5_old_token_invalid_after_resend(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """After an invitation is resent, the superseded token is rejected and only the new token works."""
    org, admin = await _create_test_org_and_admin(db_session, "OldTokCheck")
    token = await _login_and_get_token(client, admin.email)
    invitee_email = f"superseded_{uuid.uuid4().hex[:8]}@example.com"

    try:
        # 1. Create invitation
        create_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": invitee_email, "role": "AUDITOR"},
        )
        inv_id = create_resp.json()["id"]
        old_token = create_resp.json()["invitation_token"]

        # 2. Resend invitation to rotate token
        resend_resp = await client.post(
            f"/api/v1/users/invitations/{inv_id}/resend",
            headers={"Authorization": f"Bearer {token}"},
        )
        new_token = resend_resp.json()["invitation_token"]

        # 3. Verify old token is rejected by public verification
        old_verify = await client.get(f"/api/v1/auth/invitations/{old_token}")
        assert old_verify.status_code == 200
        assert old_verify.json()["valid"] is False
        assert "unrecognized" in old_verify.json()["reason"].lower()

        # 4. Attempting registration with old token fails
        old_reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": invitee_email,
                "display_name": "Old Token User",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "invitation_token": old_token,
            },
        )
        assert old_reg.status_code == 400
        assert "unrecognized invitation token" in old_reg.json()["detail"].lower()

        # 5. Public verification and registration with new token succeeds
        new_verify = await client.get(f"/api/v1/auth/invitations/{new_token}")
        assert new_verify.status_code == 200
        assert new_verify.json()["valid"] is True

        new_reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": invitee_email,
                "display_name": "New Token User",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "invitation_token": new_token,
            },
        )
        assert new_reg.status_code == 201

        # 6. Database State Assertion: exactly 1 user created, status is ACCEPTED
        inv = await db_session.get(Invitation, uuid.UUID(inv_id))
        assert inv is not None
        assert inv.status == InvitationStatus.ACCEPTED

    finally:
        await _cleanup_org(db_session, org.id)


# ==============================================================================
# CASE 6: EXISTING SAME-ORGANIZATION USER CONFLICT
# ==============================================================================


@pytest.mark.asyncio
async def test_case_6_existing_same_org_user_conflict(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Inviting an existing active member of the same organization returns 409 Conflict."""
    org, admin = await _create_test_org_and_admin(db_session, "SameOrgConf")
    token = await _login_and_get_token(client, admin.email)

    # 1. Create an existing member in the same organization
    uid = uuid.uuid4().hex[:8]
    same_email = f"member_{uid}@example.com"
    existing_member = User(
        organization_id=org.id,
        email=same_email,
        display_name="Existing Member",
        password_hash=get_password_hash("Password123!"),
        role=Role.VIEWER,
        status=UserStatus.ACTIVE,
        is_verified=True,
    )
    db_session.add(existing_member)
    await db_session.commit()

    try:
        # 2. Attempt to invite the existing member
        invite_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": same_email, "role": "SECURITY_ANALYST"},
        )
        assert invite_resp.status_code == 409
        assert "already a member of your organization" in invite_resp.json()["detail"].lower()

        # 3. Database State Assertion: no invitation created, member unchanged
        inv_check = (await db_session.execute(
            select(Invitation).where(Invitation.email == same_email)
        )).scalars().all()
        assert len(inv_check) == 0

        await db_session.refresh(existing_member)
        assert existing_member.role == Role.VIEWER

    finally:
        await _cleanup_org(db_session, org.id)


# ==============================================================================
# CASE 7: EXISTING CROSS-ORGANIZATION USER CONFLICT
# ==============================================================================


@pytest.mark.asyncio
async def test_case_7_existing_cross_org_user_conflict(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Inviting a user who belongs to a different organization returns 409 Conflict."""
    org1, admin1 = await _create_test_org_and_admin(db_session, "OrgOne")
    org2, admin2 = await _create_test_org_and_admin(db_session, "OrgTwo")
    token1 = await _login_and_get_token(client, admin1.email)

    # 1. User belongs to OrgTwo
    uid = uuid.uuid4().hex[:8]
    cross_email = f"user_{uid}@orgtwo.com"
    cross_user = User(
        organization_id=org2.id,
        email=cross_email,
        display_name="OrgTwo User",
        password_hash=get_password_hash("Password123!"),
        role=Role.AGENT_OPERATOR,
        status=UserStatus.ACTIVE,
        is_verified=True,
    )
    db_session.add(cross_user)
    await db_session.commit()

    try:
        # 2. Admin of OrgOne attempts to invite the user
        invite_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token1}"},
            json={"email": cross_email, "role": "AUDITOR"},
        )
        assert invite_resp.status_code == 409
        err_msg = invite_resp.json()["detail"].lower()
        assert "already registered to another organization" in err_msg
        assert "single-organization model" in err_msg

        # 3. Database State Assertion: cross_user still belongs to OrgTwo exclusively
        await db_session.refresh(cross_user)
        assert cross_user.organization_id == org2.id
        assert cross_user.role == Role.AGENT_OPERATOR

        # Zero invitations in OrgOne for cross_email
        inv_check = (await db_session.execute(
            select(Invitation).where(Invitation.organization_id == org1.id, Invitation.email == cross_email)
        )).scalars().all()
        assert len(inv_check) == 0

    finally:
        await _cleanup_org(db_session, org1.id)
        await _cleanup_org(db_session, org2.id)


# ==============================================================================
# CASE 8: CLIENT-SIDE ROLE MANIPULATION PREVENTION
# ==============================================================================


@pytest.mark.asyncio
async def test_case_8_client_side_role_manipulation_prevention(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Client-supplied role parameters (e.g. ADMIN) are ignored; server-side invitation role is strictly enforced."""
    org, admin = await _create_test_org_and_admin(db_session, "RoleTamper")
    token = await _login_and_get_token(client, admin.email)
    target_email = f"operator_{uuid.uuid4().hex[:8]}@example.com"

    try:
        # 1. Admin invites as AGENT_OPERATOR
        invite_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": target_email, "role": "AGENT_OPERATOR"},
        )
        raw_token = invite_resp.json()["invitation_token"]

        # 2. Invitee attempts privilege escalation by injecting "role": "ADMIN"
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": target_email,
                "display_name": "Tamper Operator",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "role": "ADMIN",
                "invitation_token": raw_token,
            },
        )
        assert reg_resp.status_code == 201
        reg_data = reg_resp.json()

        # 3. API Response Assertion: role is AGENT_OPERATOR, not ADMIN
        assert reg_data["role"] == "AGENT_OPERATOR"

        # 4. Database State Assertion: user record in PostgreSQL is AGENT_OPERATOR
        user_row = (await db_session.execute(
            select(User).where(User.email == target_email)
        )).scalar_one_or_none()
        assert user_row is not None
        assert user_row.role == Role.AGENT_OPERATOR
        assert user_row.role != Role.ADMIN

    finally:
        await _cleanup_org(db_session, org.id)


# ==============================================================================
# CASE 9: CLIENT-SIDE ORGANIZATION MANIPULATION PREVENTION
# ==============================================================================


@pytest.mark.asyncio
async def test_case_9_client_side_organization_manipulation_prevention(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Client cannot supply organization_name or bind to a different organization during invitation registration."""
    org1, admin1 = await _create_test_org_and_admin(db_session, "LegitOrg")
    token1 = await _login_and_get_token(client, admin1.email)
    target_email = f"user_{uuid.uuid4().hex[:8]}@example.com"

    try:
        # 1. Admin invites user to LegitOrg
        invite_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token1}"},
            json={"email": target_email, "role": "VIEWER"},
        )
        raw_token = invite_resp.json()["invitation_token"]

        # 2. Invitee submits registration with custom organization_name and foreign organization_id
        foreign_id = str(uuid.uuid4())
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": target_email,
                "display_name": "Tenant Tamperer",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "organization_name": "Malicious Rogue Tenant",
                "organization_id": foreign_id,
                "invitation_token": raw_token,
            },
        )
        assert reg_resp.status_code == 201
        reg_data = reg_resp.json()

        # 3. API Response Assertion: bound strictly to LegitOrg
        assert reg_data["organization_id"] == str(org1.id)

        # 4. Database State Assertion: user belongs to org1, rogue org was not created
        user_row = (await db_session.execute(
            select(User).where(User.email == target_email)
        )).scalar_one_or_none()
        assert user_row is not None
        assert user_row.organization_id == org1.id

        rogue_org = (await db_session.execute(
            select(Organization).where(Organization.name == "Malicious Rogue Tenant")
        )).scalar_one_or_none()
        assert rogue_org is None

    finally:
        await _cleanup_org(db_session, org1.id)


# ==============================================================================
# CASE 10: CONCURRENT INVITATION ACCEPTANCE (REAL ROW LOCKING)
# ==============================================================================


@pytest.mark.asyncio
async def test_case_10_concurrent_invitation_acceptance(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Two concurrent registration requests attempt to accept the same invitation token simultaneously.
    Real PostgreSQL row locking (SELECT ... FOR UPDATE) ensures exactly one succeeds and one is rejected.
    """
    org, admin = await _create_test_org_and_admin(db_session, "RaceCheck")
    token = await _login_and_get_token(client, admin.email)
    target_email = f"race_{uuid.uuid4().hex[:8]}@example.com"

    try:
        # 1. Admin creates a single pending invitation
        invite_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": target_email, "role": "AGENT_OPERATOR"},
        )
        raw_token = invite_resp.json()["invitation_token"]

        # 2. Prepare two simultaneous concurrent registration requests
        req_payload_1 = {
            "email": target_email,
            "display_name": "Racer One",
            "password": "Password123!",
            "password_confirm": "Password123!",
            "invitation_token": raw_token,
        }
        req_payload_2 = {
            "email": target_email,
            "display_name": "Racer Two",
            "password": "Password123!",
            "password_confirm": "Password123!",
            "invitation_token": raw_token,
        }

        # Dispatch both requests concurrently via asyncio.gather
        resp1, resp2 = await asyncio.gather(
            client.post("/api/v1/auth/register", json=req_payload_1),
            client.post("/api/v1/auth/register", json=req_payload_2),
            return_exceptions=False,
        )

        status_codes = [resp1.status_code, resp2.status_code]

        # 3. Concurrency Assertions: Exactly one 201 Created and one rejection (400 or 409)
        assert 201 in status_codes, f"Expected one 201 CREATED, got {status_codes}"
        assert (400 in status_codes or 409 in status_codes), f"Expected one rejection (400 or 409), got {status_codes}"

        # 4. Database State Assertion: Exactly one user exists for target_email
        users = (await db_session.execute(
            select(User).where(User.email == target_email)
        )).scalars().all()
        assert len(users) == 1, f"Expected exactly 1 user, found {len(users)}"
        assert users[0].role == Role.AGENT_OPERATOR

        # Invitation status is strictly ACCEPTED
        inv = (await db_session.execute(
            select(Invitation).where(Invitation.token_hash == hash_invitation_token(raw_token))
        )).scalar_one_or_none()
        assert inv is not None
        assert inv.status == InvitationStatus.ACCEPTED

    finally:
        await _cleanup_org(db_session, org.id)


# ==============================================================================
# CASE 11: REVOKED INVITATION REJECTION
# ==============================================================================


@pytest.mark.asyncio
async def test_case_11_revoked_invitation_rejection(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """A revoked invitation is rejected by public verification and cannot be used to register."""
    org, admin = await _create_test_org_and_admin(db_session, "RevokeCheck")
    token = await _login_and_get_token(client, admin.email)
    target_email = f"revoked_{uuid.uuid4().hex[:8]}@example.com"

    try:
        # 1. Admin creates invitation
        invite_resp = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": target_email, "role": "AUDITOR"},
        )
        inv_id = invite_resp.json()["id"]
        raw_token = invite_resp.json()["invitation_token"]

        # 2. Admin revokes the invitation
        del_resp = await client.delete(
            f"/api/v1/users/invitations/{inv_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert del_resp.status_code == 200

        # 3. Public verification rejects revoked token
        verify_resp = await client.get(f"/api/v1/auth/invitations/{raw_token}")
        assert verify_resp.status_code == 200
        verify_data = verify_resp.json()
        assert verify_data["valid"] is False
        assert "revoked" in verify_data["reason"].lower()

        # 4. Attempting registration with revoked token is rejected with 400
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": target_email,
                "display_name": "Revoked Invitee",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "invitation_token": raw_token,
            },
        )
        assert reg_resp.status_code == 400
        assert "revoked" in reg_resp.json()["detail"].lower()

        # 5. Database State Assertion: invitation status is REVOKED, zero users created
        inv = await db_session.get(Invitation, uuid.UUID(inv_id))
        assert inv is not None
        assert inv.status == InvitationStatus.REVOKED

        user_row = (await db_session.execute(
            select(User).where(User.email == target_email)
        )).scalar_one_or_none()
        assert user_row is None

    finally:
        await _cleanup_org(db_session, org.id)


# ==============================================================================
# CASE 12: INVALID LIFECYCLE STATE TRANSITIONS
# ==============================================================================


@pytest.mark.asyncio
async def test_case_12_invalid_lifecycle_state_transitions(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Verify that terminal states (ACCEPTED, REVOKED) cannot undergo invalid lifecycle mutations."""
    org, admin = await _create_test_org_and_admin(db_session, "FsmCheck")
    token = await _login_and_get_token(client, admin.email)

    try:
        # --- Sub-scenario A: ACCEPTED invitation cannot be revoked or resent ---
        email_a = f"accepted_{uuid.uuid4().hex[:8]}@example.com"
        inv_a = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": email_a, "role": "VIEWER"},
        )
        inv_a_id = inv_a.json()["id"]
        raw_token_a = inv_a.json()["invitation_token"]

        # Accept the invitation
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": email_a,
                "display_name": "Accepted User",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "invitation_token": raw_token_a,
            },
        )

        # 1. Cannot revoke ACCEPTED invitation
        rev_a = await client.delete(
            f"/api/v1/users/invitations/{inv_a_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert rev_a.status_code == 400
        assert "cannot revoke invitation with status accepted" in rev_a.json()["detail"].lower()

        # 2. Cannot resend ACCEPTED invitation
        resend_a = await client.post(
            f"/api/v1/users/invitations/{inv_a_id}/resend",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resend_a.status_code == 400
        assert "cannot resend invitation with status accepted" in resend_a.json()["detail"].lower()

        # --- Sub-scenario B: REVOKED invitation cannot be revoked again ---
        email_b = f"revoked_{uuid.uuid4().hex[:8]}@example.com"
        inv_b = await client.post(
            "/api/v1/users/invite",
            headers={"Authorization": f"Bearer {token}"},
            json={"email": email_b, "role": "VIEWER"},
        )
        inv_b_id = inv_b.json()["id"]

        # First revocation succeeds
        del_b_1 = await client.delete(
            f"/api/v1/users/invitations/{inv_b_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert del_b_1.status_code == 200

        # Second revocation fails
        del_b_2 = await client.delete(
            f"/api/v1/users/invitations/{inv_b_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert del_b_2.status_code == 400
        assert "cannot revoke invitation with status revoked" in del_b_2.json()["detail"].lower()

        # --- Database State Assertion: statuses remain strictly preserved ---
        row_a = await db_session.get(Invitation, uuid.UUID(inv_a_id))
        assert row_a is not None
        assert row_a.status == InvitationStatus.ACCEPTED

        row_b = await db_session.get(Invitation, uuid.UUID(inv_b_id))
        assert row_b is not None
        assert row_b.status == InvitationStatus.REVOKED

    finally:
        await _cleanup_org(db_session, org.id)
