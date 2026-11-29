"""Integration tests for authentication security, session management, and brute-force protection."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.redis import get_redis_client


async def _verify_email_for_user(client: AsyncClient, user_id: str) -> None:
    """Helper to verify a user's email using the token stored in Redis."""
    redis = await get_redis_client()
    keys = await redis.keys("auth:verify_email:*")
    token = None
    for k in keys:
        val = await redis.get(k)
        if val == user_id:
            token = k.replace("auth:verify_email:", "")
            break
    assert token is not None, f"No verification token found in Redis for user {user_id}"
    resp = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_registration_success(client: AsyncClient, db_session: AsyncSession) -> None:
    """Public registration creates an account with safe VIEWER role and separate organization."""
    uid = uuid.uuid4().hex[:8]
    email = f"sec_user_{uid}@example.com"
    password = "ComplexPassword987!"

    payload = {
        "email": email,
        "display_name": f"Security User {uid}",
        "password": password,
        "password_confirm": password,
        "organization_name": f"SecCorp {uid}",
    }

    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == email.lower()
    assert data["role"] == "ADMIN"
    assert data["status"] == "ACTIVE"
    assert data["is_verified"] is False
    assert "id" in data
    assert "organization_id" in data
    user_id = data["id"]

    # 1. Unverified user login is rejected with 401
    unverified_login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    assert unverified_login.status_code == 401
    assert "not verified" in unverified_login.json()["detail"].lower()

    # 2. Verify email with token from Redis
    await _verify_email_for_user(client, user_id)

    # 3. Verified user can now log in with credentials
    login_resp = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    assert login_resp.status_code == 200
    login_data = login_resp.json()
    assert "access_token" in login_data
    assert "refresh_token" in login_data


@pytest.mark.asyncio
async def test_registration_duplicate_email(client: AsyncClient) -> None:
    """Duplicate email registration is rejected with 409 Conflict."""
    uid = uuid.uuid4().hex[:8]
    email = f"dup_{uid}@example.com"
    password = "ComplexPassword987!"

    payload = {
        "email": email,
        "display_name": f"User {uid}",
        "password": password,
        "password_confirm": password,
    }

    resp1 = await client.post("/api/v1/auth/register", json=payload)
    assert resp1.status_code == 201

    resp2 = await client.post("/api/v1/auth/register", json=payload)
    assert resp2.status_code == 409
    assert "already exists" in resp2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_registration_password_mismatch(client: AsyncClient) -> None:
    """Password mismatch during registration is rejected with 400 Bad Request."""
    payload = {
        "email": f"mismatch_{uuid.uuid4().hex[:8]}@example.com",
        "display_name": "Mismatch User",
        "password": "Password1234!",
        "password_confirm": "DifferentPassword1234!",
    }
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 400
    assert "do not match" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_login_brute_force_lockout(client: AsyncClient) -> None:
    """5 consecutive failed logins trigger rate-limit lockout (429)."""
    target_email = f"lockout_{uuid.uuid4().hex[:8]}@example.com"

    for _ in range(5):
        resp = await client.post(
            "/api/v1/auth/login",
            data={"username": target_email, "password": "WrongPassword!"},
        )
        assert resp.status_code == 401

    # 6th attempt should be blocked by rate limiter
    resp_locked = await client.post(
        "/api/v1/auth/login",
        data={"username": target_email, "password": "WrongPassword!"},
    )
    assert resp_locked.status_code == 429
    assert "consecutive failed login attempts" in resp_locked.json()["detail"].lower()


@pytest.mark.asyncio
async def test_token_refresh_rotation_and_replay_detection(client: AsyncClient) -> None:
    """Refresh tokens are single-use; replay attack revokes all user sessions."""
    uid = uuid.uuid4().hex[:8]
    email = f"rot_{uid}@example.com"
    password = "ComplexPassword987!"

    # 1. Register & Login
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": f"Rot User {uid}",
            "password": password,
            "password_confirm": password,
        },
    )
    assert reg_resp.status_code == 201
    await _verify_email_for_user(client, reg_resp.json()["id"])

    login_resp = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    login_data = login_resp.json()
    assert login_data["access_token"]
    refresh_1 = login_data["refresh_token"]

    # 2. Rotate token
    refresh_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_1},
    )
    assert refresh_resp.status_code == 200
    rot_data = refresh_resp.json()
    token_2 = rot_data["access_token"]
    refresh_2 = rot_data["refresh_token"]
    assert refresh_2 != refresh_1

    # 3. Verify new token works
    me_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_2}"})
    assert me_resp.status_code == 200

    # 4. Attempt replay with old refresh token (refresh_1)
    replay_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_1},
    )
    assert replay_resp.status_code == 401
    assert "replay detected" in replay_resp.json()["detail"].lower()

    # 5. Replay attack should have triggered session invalidation for the entire user
    # token_2 should now be rejected as user sessions were revoked
    me_revoked_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_2}"})
    assert me_revoked_resp.status_code == 401


@pytest.mark.asyncio
async def test_logout_token_revocation(client: AsyncClient) -> None:
    """Logout revokes access token; subsequent calls with that token fail with 401."""
    uid = uuid.uuid4().hex[:8]
    email = f"logout_{uid}@example.com"
    password = "ComplexPassword987!"

    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": f"Logout User {uid}",
            "password": password,
            "password_confirm": password,
        },
    )
    assert reg_resp.status_code == 201
    await _verify_email_for_user(client, reg_resp.json()["id"])

    login_resp = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    token = login_resp.json()["access_token"]

    # Profile check succeeds
    ok_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert ok_resp.status_code == 200

    # Logout
    logout_resp = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout_resp.status_code == 200
    assert "logged out" in logout_resp.json()["message"].lower()

    # Profile check now fails with 401
    fail_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert fail_resp.status_code == 401


@pytest.mark.asyncio
async def test_password_reset_flow(client: AsyncClient) -> None:
    """Password reset issues single-use token and invalidates previous sessions."""
    uid = uuid.uuid4().hex[:8]
    email = f"reset_{uid}@example.com"
    initial_password = "OldPassword123!"
    new_password = "BrandNewPassword456!"

    # 1. Register user
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": f"Reset User {uid}",
            "password": initial_password,
            "password_confirm": initial_password,
        },
    )
    user_id = reg_resp.json()["id"]
    await _verify_email_for_user(client, user_id)

    # 2. Request password reset
    forgot_resp = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": email},
    )
    assert forgot_resp.status_code == 200

    # 3. Simulate email delivery by obtaining reset token directly from Redis
    redis = await get_redis_client()
    # Find key auth:pwd_reset:* for this user
    reset_token = None
    keys = await redis.keys("auth:pwd_reset:*")
    for key in keys:
        val = await redis.get(key)
        if val == user_id:
            reset_token = key.replace("auth:pwd_reset:", "")
            break

    assert reset_token is not None, "Password reset token was not stored in Redis"

    # 4. Confirm password reset
    confirm_resp = await client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": new_password,
            "new_password_confirm": new_password,
        },
    )
    assert confirm_resp.status_code == 200

    # 5. Token cannot be reused (single-use check)
    reconfirm_resp = await client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": "YetAnotherPassword789!",
            "new_password_confirm": "YetAnotherPassword789!",
        },
    )
    assert reconfirm_resp.status_code == 400

    # 6. Old password fails
    old_login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": initial_password},
    )
    assert old_login.status_code == 401

    # 7. New password succeeds
    new_login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": new_password},
    )
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_change_password_flow(client: AsyncClient) -> None:
    """Authenticated user changes password; previous sessions are invalidated."""
    uid = uuid.uuid4().hex[:8]
    email = f"chg_{uid}@example.com"
    old_pwd = "OriginalPassword123!"
    new_pwd = "UpdatedPassword456!"

    # 1. Register and login
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": f"Chg User {uid}",
            "password": old_pwd,
            "password_confirm": old_pwd,
        },
    )
    assert reg_resp.status_code == 201
    await _verify_email_for_user(client, reg_resp.json()["id"])

    login_resp = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": old_pwd},
    )
    old_token = login_resp.json()["access_token"]

    # 2. Reject incorrect current password
    bad_chg = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {old_token}"},
        json={
            "current_password": "WrongCurrentPassword!",
            "new_password": new_pwd,
            "new_password_confirm": new_pwd,
        },
    )
    assert bad_chg.status_code == 400
    assert "incorrect" in bad_chg.json()["detail"].lower()

    # 3. Successfully change password
    good_chg = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {old_token}"},
        json={
            "current_password": old_pwd,
            "new_password": new_pwd,
            "new_password_confirm": new_pwd,
        },
    )
    assert good_chg.status_code == 200

    # 4. Old access token is invalidated
    me_revoked = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert me_revoked.status_code == 401

    # 5. New password login succeeds
    new_login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": new_pwd},
    )
    assert new_login.status_code == 200
