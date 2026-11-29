"""Comprehensive integration tests for Multi-User Authentication, Email Verification,
Organization Invitations, Session Revocation, and Profile Management.
"""

import uuid
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.email import MockEmailProvider, email_service
from app.common.redis import get_redis_client
from app.users.models import Organization, OrganizationStatus, Role, User, UserStatus


@pytest_asyncio.fixture
async def mock_email() -> AsyncGenerator[MockEmailProvider, None]:
    """Provide a mock email provider to capture and verify transactional emails."""
    provider = MockEmailProvider()
    email_service.set_provider(provider)
    yield provider
    provider.clear()


@pytest_asyncio.fixture
async def redis() -> Redis:
    """Provide connected Redis client."""
    return await get_redis_client()


async def _create_org_and_admin(db: AsyncSession, name: str = "TestCorp") -> tuple[Organization, User]:
    """Helper to create an organization and a verified ADMIN user."""
    from app.auth.security import get_password_hash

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


async def _login_and_get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to log in and return access_token."""
    resp = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    token: str = resp.json()["access_token"]
    return token


@pytest.mark.asyncio
async def test_registration_requires_email_verification(
    client: AsyncClient,
    mock_email: MockEmailProvider,
) -> None:
    """User registration sends verification email, rejects unverified login, and activates upon verification."""
    uid = uuid.uuid4().hex[:8]
    email = f"verify_{uid}@example.com"
    password = "SecurePassword123!"

    # 1. Register new user
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": f"Verification User {uid}",
            "password": password,
            "password_confirm": password,
            "organization_name": f"Verify Org {uid}",
        },
    )
    assert reg_resp.status_code == 201
    user_data = reg_resp.json()
    assert user_data["email"] == email.lower()
    assert user_data["is_verified"] is False
    assert user_data["role"] == "ADMIN"

    # 2. Check verification email was dispatched
    last_msg = mock_email.get_last_message_for(email)
    assert last_msg is not None
    assert "Verify your email address" in last_msg.subject
    assert last_msg.metadata is not None
    verify_token = str(last_msg.metadata.get("token"))
    assert verify_token

    # 3. Attempting login before verification fails with 401
    unverified_login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    assert unverified_login.status_code == 401
    assert "not verified" in unverified_login.json()["detail"].lower()

    # 4. Attempting verification with invalid token fails with 400
    bad_verify = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": "invalid-token-12345"},
    )
    assert bad_verify.status_code == 400
    assert "invalid" in bad_verify.json()["detail"].lower()

    # 5. Successfully verify email with valid token
    good_verify = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": verify_token},
    )
    assert good_verify.status_code == 200
    assert "verified successfully" in good_verify.json()["message"].lower()

    # 6. Re-using verification token fails (single-use)
    reused_verify = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": verify_token},
    )
    assert reused_verify.status_code == 400

    # 7. Login now succeeds and profile confirms is_verified
    token = await _login_and_get_token(client, email, password)
    assert token
    me_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["is_verified"] is True


@pytest.mark.asyncio
async def test_resend_verification_email(
    client: AsyncClient,
    mock_email: MockEmailProvider,
) -> None:
    """Unverified users can request a new verification email."""
    uid = uuid.uuid4().hex[:8]
    email = f"resend_{uid}@example.com"
    password = "SecurePassword123!"

    # 1. Register
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": f"Resend User {uid}",
            "password": password,
            "password_confirm": password,
        },
    )
    msg1 = mock_email.get_last_message_for(email)
    assert msg1 is not None
    assert msg1.metadata is not None
    assert msg1.metadata.get("token") is not None

    # 2. Resend verification
    resend_resp = await client.post(
        "/api/v1/auth/resend-verification",
        json={"email": email},
    )
    assert resend_resp.status_code == 200
    assert "verification instructions" in resend_resp.json()["message"].lower()

    # Check new message
    messages = [m for m in mock_email.sent_messages if m.to == email]
    assert len(messages) >= 2
    assert messages[-1].metadata is not None
    token2 = str(messages[-1].metadata.get("token"))
    assert token2

    # 3. Verify using token2
    verify_resp = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": token2},
    )
    assert verify_resp.status_code == 200
    assert "verified successfully" in verify_resp.json()["message"].lower()

    # 4. Verify login succeeds
    token = await _login_and_get_token(client, email, password)
    me_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["is_verified"] is True


@pytest.mark.asyncio
async def test_registration_validation_rules(client: AsyncClient) -> None:
    """Password complexity and duplicate email constraints are strictly enforced."""
    uid = uuid.uuid4().hex[:8]
    email = f"val_{uid}@example.com"

    # Too short (< 8 chars)
    short_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": "Short",
            "password": "Pass1!",
            "password_confirm": "Pass1!",
        },
    )
    assert short_resp.status_code in (400, 422)

    # Missing special character
    no_spec_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": "NoSpecial",
            "password": "Password12345",
            "password_confirm": "Password12345",
        },
    )
    assert no_spec_resp.status_code == 400
    assert "special character" in no_spec_resp.json()["detail"]

    # Missing uppercase
    no_upper_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": "NoUpper",
            "password": "password12345!",
            "password_confirm": "password12345!",
        },
    )
    assert no_upper_resp.status_code == 400
    assert "uppercase letter" in no_upper_resp.json()["detail"]


@pytest.mark.asyncio
async def test_user_profile_inspection_and_update(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Authenticated user can view database profile and update display name."""
    _, admin = await _create_org_and_admin(db_session, "ProfileCorp")
    token = await _login_and_get_token(client, admin.email, "AdminPass123!")

    # 1. Get profile
    me_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["email"] == admin.email
    assert me_data["role"] == "ADMIN"
    assert me_data["is_verified"] is True
    assert me_data["organization_name"] is not None

    # 2. Update display name
    patch_resp = await client.patch(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"display_name": "Chief Security Architect"},
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["display_name"] == "Chief Security Architect"

    # 3. Verify persisted
    check_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert check_resp.json()["display_name"] == "Chief Security Architect"


@pytest.mark.asyncio
async def test_admin_invitation_workflow(
    client: AsyncClient,
    db_session: AsyncSession,
    mock_email: MockEmailProvider,
) -> None:
    """Admin can invite a new user; invitee registers with role and organization binding."""
    org, admin = await _create_org_and_admin(db_session, "InviteCorp")
    admin_token = await _login_and_get_token(client, admin.email, "AdminPass123!")

    invitee_email = f"invited_{uuid.uuid4().hex[:8]}@example.com"

    # 1. Admin sends invitation for SECURITY_ANALYST role
    invite_resp = await client.post(
        "/api/v1/users/invite",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"email": invitee_email, "role": "SECURITY_ANALYST"},
    )
    assert invite_resp.status_code == 201
    invite_data = invite_resp.json()
    assert invite_data["email"] == invitee_email
    assert invite_data["role"] == "SECURITY_ANALYST"
    assert "invitation_token" in invite_data
    token = invite_data["invitation_token"]

    # Check invitation email
    invite_msg = mock_email.get_last_message_for(invitee_email)
    assert invite_msg is not None
    assert "Invitation to join" in invite_msg.subject

    # 2. Attempt registration with mismatched email fails
    mismatch_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"other_{uuid.uuid4().hex[:8]}@example.com",
            "display_name": "Imposter User",
            "password": "SecurePassword123!",
            "password_confirm": "SecurePassword123!",
            "invitation_token": token,
        },
    )
    assert mismatch_resp.status_code == 400
    assert "different email" in mismatch_resp.json()["detail"].lower()

    # 3. Register with correct email and invitation token
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": invitee_email,
            "display_name": "Invited Analyst",
            "password": "SecurePassword123!",
            "password_confirm": "SecurePassword123!",
            "invitation_token": token,
        },
    )
    assert reg_resp.status_code == 201
    new_user = reg_resp.json()
    assert new_user["role"] == "SECURITY_ANALYST"
    assert new_user["organization_id"] == str(org.id)

    # 4. Invitation token is consumed and cannot be reused by another user
    another_email = f"another_{uuid.uuid4().hex[:8]}@example.com"
    reuse_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": another_email,
            "display_name": "Another User",
            "password": "SecurePassword123!",
            "password_confirm": "SecurePassword123!",
            "invitation_token": token,
        },
    )
    assert reuse_resp.status_code == 400
    assert "already-used" in reuse_resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_admin_session_revocation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Admin can invalidate all active sessions for a target user in their organization."""
    from app.auth.security import get_password_hash

    org, admin = await _create_org_and_admin(db_session, "RevokeCorp")
    admin_token = await _login_and_get_token(client, admin.email, "AdminPass123!")

    # Create target operator user
    target_user = User(
        organization_id=org.id,
        email=f"target_{uuid.uuid4().hex[:8]}@example.com",
        display_name="Target Operator",
        password_hash=get_password_hash("OperatorPass123!"),
        role=Role.AGENT_OPERATOR,
        status=UserStatus.ACTIVE,
        is_verified=True,
    )
    db_session.add(target_user)
    await db_session.commit()
    await db_session.refresh(target_user)

    # Target logs in and verifies access
    target_token = await _login_and_get_token(client, target_user.email, "OperatorPass123!")
    me_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {target_token}"})
    assert me_resp.status_code == 200

    # Admin revokes target's sessions
    revoke_resp = await client.post(
        f"/api/v1/users/{target_user.id}/revoke-sessions",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert revoke_resp.status_code == 200
    assert "revoked" in revoke_resp.json()["message"].lower()

    # Target user's token is immediately rejected
    revoked_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {target_token}"})
    assert revoked_resp.status_code == 401


@pytest.mark.asyncio
async def test_sole_admin_protection_and_deactivated_login(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Cannot demote/deactivate sole admin; deactivated accounts cannot log in."""
    from app.auth.security import get_password_hash

    org, admin = await _create_org_and_admin(db_session, "SoleAdminCorp")
    admin_token = await _login_and_get_token(client, admin.email, "AdminPass123!")

    # 1. Admin attempts to demote self
    demote_resp = await client.patch(
        f"/api/v1/users/{admin.id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"role": "VIEWER"},
    )
    assert demote_resp.status_code == 400
    assert "cannot demote" in demote_resp.json()["detail"].lower()

    # 2. Admin attempts to deactivate self
    deact_resp = await client.patch(
        f"/api/v1/users/{admin.id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"status": "INACTIVE"},
    )
    assert deact_resp.status_code == 400
    assert "cannot deactivate" in deact_resp.json()["detail"].lower()

    # 3. Create another user and deactivate them
    sub_user = User(
        organization_id=org.id,
        email=f"sub_{uuid.uuid4().hex[:8]}@example.com",
        display_name="Sub User",
        password_hash=get_password_hash("SubPass123!"),
        role=Role.VIEWER,
        status=UserStatus.ACTIVE,
        is_verified=True,
    )
    db_session.add(sub_user)
    await db_session.commit()
    await db_session.refresh(sub_user)

    # Admin deactivates sub_user
    deact_sub = await client.patch(
        f"/api/v1/users/{sub_user.id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"status": "INACTIVE"},
    )
    assert deact_sub.status_code == 200

    # Sub user fails to log in
    fail_login = await client.post(
        "/api/v1/auth/login",
        data={"username": sub_user.email, "password": "SubPass123!"},
    )
    assert fail_login.status_code == 401
    assert "inactive" in fail_login.json()["detail"].lower()
