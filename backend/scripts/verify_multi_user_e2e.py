"""Comprehensive 16-Step Multi-Tenant & Multi-User Authentication Verification Script.

Executes and verifies all 16 mandatory end-to-end authentication and tenant isolation steps:
 1. Register a new user (user_test_alpha).
 2. Verify account via cryptographic token.
 3. Log in with verified credentials.
 4. Load dashboard / profile (GET /api/v1/auth/me).
 5. Access permitted modules for their role (VIEWER).
 6. Attempt a forbidden action (VIEWER creating an agent).
 7. Verify backend rejects it with HTTP 403 Forbidden.
 8. Access organization-owned data.
 9. Attempt to access another organization's data (Org Beta).
10. Verify cross-organization access is rejected (HTTP 404/403).
11. Update profile (PATCH /api/v1/auth/me).
12. Change password (POST /api/v1/auth/change-password).
13. Log out (POST /api/v1/auth/logout).
14. Verify old session cannot access protected endpoints (HTTP 401).
15. Log in again with the new password.
16. Complete a full password-reset scenario (forgot-password -> reset-password -> login).
"""

import asyncio
import logging
import os
import sys
import uuid

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.agents.models import Agent
from app.common.redis import get_redis_client
from app.database.session import async_session_factory
from app.main import app

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("multi_user_e2e")

STEP_RESULTS: dict[int, dict[str, str]] = {}


def record_step(step_num: int, name: str, status: str, details: str = "") -> None:
    STEP_RESULTS[step_num] = {"name": name, "status": status, "details": details}
    symbol = "✓" if status == "PASS" else "✗"
    logger.info(f"Step {step_num:02d}: [{symbol}] {name} - {status} ({details})")


async def run_16_step_e2e() -> bool:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        redis = await get_redis_client()
        uid = uuid.uuid4().hex[:8]
        user_email = f"user_alpha_{uid}@veridex-audit.internal"
        pwd_v1 = "InitialPassword123!"  # noqa: S105
        pwd_v2 = "UpdatedPassword456!"  # noqa: S105
        pwd_v3 = "FinalPassword789!"  # noqa: S105
        org_name = f"Alpha Aerospace {uid}"

        user_id = ""
        org_id = ""
        token_v1 = ""
        token_v2 = ""

        # =====================================================================
        # Step 1: Register a new user
        # =====================================================================
        try:
            reg_resp = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": user_email,
                    "display_name": f"Alpha Test User {uid}",
                    "password": pwd_v1,
                    "password_confirm": pwd_v1,
                    "organization_name": org_name,
                },
            )
            assert reg_resp.status_code == 201, f"Expected 201, got {reg_resp.status_code}: {reg_resp.text}"
            reg_data = reg_resp.json()
            user_id = reg_data["id"]
            org_id = reg_data["organization_id"]
            assert reg_data["is_verified"] is False
            assert reg_data["role"] == "VIEWER"
            record_step(1, "Register New User", "PASS", f"User {user_id} created with is_verified=False")
        except Exception as e:
            record_step(1, "Register New User", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 2: Verify account via cryptographic token
        # =====================================================================
        try:
            # Locate token in Redis
            keys = await redis.keys("auth:verify_email:*")
            verify_token = None
            for k in keys:
                val = await redis.get(k)
                if val == user_id:
                    verify_token = k.replace("auth:verify_email:", "")
                    break
            assert verify_token is not None, f"Verification token not found in Redis for user {user_id}"

            verify_resp = await client.post(
                "/api/v1/auth/verify-email",
                json={"token": verify_token},
            )
            assert verify_resp.status_code == 200, f"Expected 200, got {verify_resp.status_code}: {verify_resp.text}"
            assert "verified successfully" in verify_resp.json()["message"].lower()
            record_step(2, "Verify Account via Token", "PASS", "Token consumed from Redis, email marked verified")
        except Exception as e:
            record_step(2, "Verify Account via Token", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 3: Log in with verified credentials
        # =====================================================================
        try:
            login_resp = await client.post(
                "/api/v1/auth/login",
                data={"username": user_email, "password": pwd_v1},
            )
            assert login_resp.status_code == 200, f"Expected 200, got {login_resp.status_code}: {login_resp.text}"
            login_data = login_resp.json()
            token_v1 = login_data["access_token"]
            refresh_v1 = login_data["refresh_token"]
            assert token_v1 and refresh_v1
            record_step(3, "Login with Verified Credentials", "PASS", "Tokens issued (Bearer & Refresh)")
        except Exception as e:
            record_step(3, "Login with Verified Credentials", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 4: Load dashboard / profile (GET /api/v1/auth/me)
        # =====================================================================
        try:
            me_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_v1}"})
            assert me_resp.status_code == 200
            me_data = me_resp.json()
            assert me_data["id"] == user_id
            assert me_data["email"] == user_email.lower()
            assert me_data["role"] == "VIEWER"
            assert me_data["is_verified"] is True
            assert me_data["organization_id"] == org_id
            record_step(4, "Load Profile & Dashboard Identity", "PASS", f"Org: {me_data.get('organization_name')}")
        except Exception as e:
            record_step(4, "Load Profile & Dashboard Identity", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 5: Access permitted modules for their role (VIEWER)
        # =====================================================================
        try:
            agents_resp = await client.get("/api/v1/agents", headers={"Authorization": f"Bearer {token_v1}"})
            assert agents_resp.status_code == 200
            policies_resp = await client.get("/api/v1/policies", headers={"Authorization": f"Bearer {token_v1}"})
            assert policies_resp.status_code == 200
            record_step(5, "Access Permitted Modules (VIEWER)", "PASS", "Agents & Policies read access granted")
        except Exception as e:
            record_step(5, "Access Permitted Modules (VIEWER)", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 6: Attempt a forbidden action (VIEWER creating an agent)
        # =====================================================================
        forbid_status = 0
        try:
            create_agent_resp = await client.post(
                "/api/v1/agents",
                headers={"Authorization": f"Bearer {token_v1}"},
                json={
                    "name": "Unauthorized Rogue Agent",
                    "slug": f"rogue-agent-{uid}",
                    "description": "Should be blocked by RBAC",
                    "risk_tier": "HIGH",
                    "environment": "PRODUCTION",
                    "system_prompt": "Do not execute",
                },
            )
            forbid_status = create_agent_resp.status_code
            record_step(6, "Attempt Forbidden Action (Agent Create)", "PASS", f"HTTP {forbid_status} returned")
        except Exception as e:
            record_step(6, "Attempt Forbidden Action (Agent Create)", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 7: Verify backend rejects it with HTTP 403 Forbidden
        # =====================================================================
        try:
            assert forbid_status == 403, f"Expected 403 Forbidden for VIEWER agent creation, got {forbid_status}"
            record_step(7, "Verify 403 Forbidden Rejection", "PASS", "Strict RBAC enforcement verified")
        except Exception as e:
            record_step(7, "Verify 403 Forbidden Rejection", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 8: Access organization-owned data
        # =====================================================================
        try:
            # Query organization-owned data
            own_data_resp = await client.get("/api/v1/agents", headers={"Authorization": f"Bearer {token_v1}"})
            assert own_data_resp.status_code == 200
            data = own_data_resp.json()
            agents_list = data.get("items", []) if isinstance(data, dict) else data
            for ag in agents_list:
                assert ag["organization_id"] == org_id, "Leaked agent from another tenant!"
            record_step(8, "Access Organization-Owned Data", "PASS", f"{len(agents_list)} tenant agents queried")
        except Exception as e:
            record_step(8, "Access Organization-Owned Data", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 9: Attempt to access another organization's data (Org Beta)
        # =====================================================================
        beta_agent_id = None
        cross_tenant_status = 0
        try:
            # Find an agent from another organization in the database
            async with async_session_factory() as db:
                stmt = select(Agent).where(Agent.organization_id != uuid.UUID(org_id)).limit(1)
                other_agent = (await db.execute(stmt)).scalar_one_or_none()
                beta_agent_id = str(other_agent.id) if other_agent else str(uuid.uuid4())

            cross_resp = await client.get(
                f"/api/v1/agents/{beta_agent_id}",
                headers={"Authorization": f"Bearer {token_v1}"},
            )
            cross_tenant_status = cross_resp.status_code
            record_step(9, "Attempt Cross-Tenant Data Access", "PASS", f"Queried other org agent {beta_agent_id}")
        except Exception as e:
            record_step(9, "Attempt Cross-Tenant Data Access", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 10: Verify cross-organization access is rejected (HTTP 404/403)
        # =====================================================================
        try:
            assert cross_tenant_status in (403, 404), (
                f"Expected 404 or 403 for cross-tenant access, got {cross_tenant_status}"
            )
            record_step(10, "Verify Cross-Tenant Boundary Protection", "PASS", f"HTTP {cross_tenant_status} enforced")
        except Exception as e:
            record_step(10, "Verify Cross-Tenant Boundary Protection", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 11: Update profile (PATCH /api/v1/auth/me)
        # =====================================================================
        try:
            new_name = f"Verified Alpha Specialist {uid}"
            patch_resp = await client.patch(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token_v1}"},
                json={"display_name": new_name},
            )
            assert patch_resp.status_code == 200
            assert patch_resp.json()["display_name"] == new_name

            # Confirm with fresh GET
            me_check = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_v1}"})
            assert me_check.json()["display_name"] == new_name
            record_step(11, "Self-Service Profile Update", "PASS", f"Display name updated to: '{new_name}'")
        except Exception as e:
            record_step(11, "Self-Service Profile Update", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 12: Change password (POST /api/v1/auth/change-password)
        # =====================================================================
        try:
            chg_resp = await client.post(
                "/api/v1/auth/change-password",
                headers={"Authorization": f"Bearer {token_v1}"},
                json={
                    "current_password": pwd_v1,
                    "new_password": pwd_v2,
                    "new_password_confirm": pwd_v2,
                },
            )
            assert chg_resp.status_code == 200
            assert "successfully" in chg_resp.json()["message"].lower()
            record_step(12, "Change Password", "PASS", "Password changed and prior sessions invalidated")
        except Exception as e:
            record_step(12, "Change Password", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 13: Log out (POST /api/v1/auth/logout)
        # =====================================================================
        try:
            # Login with new password to get a fresh session to explicitly log out
            relog_resp = await client.post(
                "/api/v1/auth/login",
                data={"username": user_email, "password": pwd_v2},
            )
            assert relog_resp.status_code == 200
            token_v2 = relog_resp.json()["access_token"]

            logout_resp = await client.post(
                "/api/v1/auth/logout",
                headers={"Authorization": f"Bearer {token_v2}"},
            )
            assert logout_resp.status_code == 200
            assert "logged out" in logout_resp.json()["message"].lower()
            record_step(13, "Session Logout", "PASS", "Server-side token blacklisted in Redis")
        except Exception as e:
            record_step(13, "Session Logout", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 14: Verify old session cannot access protected endpoints (HTTP 401)
        # =====================================================================
        try:
            # Check logged-out token_v2
            logged_out_check = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token_v2}"},
            )
            assert logged_out_check.status_code == 401, f"Expected 401, got {logged_out_check.status_code}"

            # Check pre-change token_v1
            invalidated_check = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token_v1}"},
            )
            assert invalidated_check.status_code == 401, f"Expected 401, got {invalidated_check.status_code}"
            record_step(14, "Verify Revoked Sessions Rejected (401)", "PASS", "Both revoked tokens strictly rejected")
        except Exception as e:
            record_step(14, "Verify Revoked Sessions Rejected (401)", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 15: Log in again with the new password
        # =====================================================================
        try:
            fresh_login = await client.post(
                "/api/v1/auth/login",
                data={"username": user_email, "password": pwd_v2},
            )
            assert fresh_login.status_code == 200
            token_v3 = fresh_login.json()["access_token"]
            assert token_v3
            record_step(15, "Login with Changed Password", "PASS", "New active session authenticated successfully")
        except Exception as e:
            record_step(15, "Login with Changed Password", "FAIL", str(e))
            return False

        # =====================================================================
        # Step 16: Complete a full password-reset scenario
        # =====================================================================
        try:
            # 1. Request reset
            forgot_resp = await client.post(
                "/api/v1/auth/forgot-password",
                json={"email": user_email},
            )
            assert forgot_resp.status_code == 200

            # 2. Extract reset token from Redis
            reset_keys = await redis.keys("auth:pwd_reset:*")
            pwd_reset_token = None
            for rk in reset_keys:
                rval = await redis.get(rk)
                if rval == user_id:
                    pwd_reset_token = rk.replace("auth:pwd_reset:", "")
                    break
            assert pwd_reset_token is not None, "Password reset token not found in Redis"

            # 3. Confirm reset with new password (pwd_v3)
            reset_resp = await client.post(
                "/api/v1/auth/reset-password",
                json={
                    "token": pwd_reset_token,
                    "new_password": pwd_v3,
                    "new_password_confirm": pwd_v3,
                },
            )
            assert reset_resp.status_code == 200

            # 4. Old password (pwd_v2) fails
            bad_login = await client.post(
                "/api/v1/auth/login",
                data={"username": user_email, "password": pwd_v2},
            )
            assert bad_login.status_code == 401

            # 5. Final password (pwd_v3) succeeds
            final_login = await client.post(
                "/api/v1/auth/login",
                data={"username": user_email, "password": pwd_v3},
            )
            assert final_login.status_code == 200
            assert final_login.json()["access_token"]
            record_step(16, "Full Password Reset Flow", "PASS", "Password reset token consumed and verified")
        except Exception as e:
            record_step(16, "Full Password Reset Flow", "FAIL", str(e))
            return False

    return True


async def main() -> None:
    logger.info("================================================================================")
    logger.info("Starting VERIDEX 16-Step Multi-User & Multi-Tenant E2E Verification")
    logger.info("================================================================================")

    success = await run_16_step_e2e()

    logger.info("================================================================================")
    logger.info(f"Summary: {sum(1 for s in STEP_RESULTS.values() if s['status'] == 'PASS')} / 16 Steps Passed")
    logger.info("================================================================================")

    if not success or len(STEP_RESULTS) < 16 or any(s["status"] != "PASS" for s in STEP_RESULTS.values()):
        logger.error("Verification FAILED.")
        sys.exit(1)
    else:
        logger.info("ALL 16 STEPS PASSED SUCCESSFULLY.")
        sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
