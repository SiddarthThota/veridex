"""Integration tests for Email Verification Delivery, SMTP Errors, Rate Limiting, and Tokens."""

import asyncio
import logging
import secrets
import uuid
from collections.abc import AsyncGenerator
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from redis.asyncio import Redis

from app.auth.security import get_password_hash
from app.common.config import get_settings
from app.common.email import (
    ConsoleEmailProvider,
    EmailMessage,
    MockEmailProvider,
    SMTPEmailProvider,
    email_service,
)
from app.common.redis import get_redis_client
from app.users.models import Organization, OrganizationStatus, Role, User, UserStatus


class ControlledSMTPServer:
    """Lightweight in-process RFC 5321 compliant SMTP test server."""

    def __init__(self, host: str = "127.0.0.1", port: int = 1025) -> None:
        self.host = host
        self.port = port
        self.received_messages: list[dict[str, Any]] = []
        self.server: asyncio.Server | None = None
        self.require_auth: bool = False
        self.valid_user: str = "testuser"
        self.valid_pass: str = "testpass"

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.write(b"220 127.0.0.1 Veridex Controlled Test Mailbox Ready\r\n")
        await writer.drain()

        mail_from = ""
        rcpt_to: list[str] = []
        data_buffer = bytearray()
        auth_stage = 0

        while True:
            line = await reader.readline()
            if not line:
                break
            line_str = line.decode("utf-8", errors="replace").strip()
            upper = line_str.upper()

            if upper.startswith("QUIT"):
                writer.write(b"221 2.0.0 Service closing transmission channel\r\n")
                await writer.drain()
                break

            if upper.startswith("EHLO") or upper.startswith("HELO"):
                if self.require_auth:
                    writer.write(b"250-127.0.0.1 Hello\r\n250-AUTH LOGIN\r\n250 8BITMIME\r\n")
                else:
                    writer.write(b"250-127.0.0.1 Hello\r\n250 8BITMIME\r\n")
                await writer.drain()
                continue

            if upper.startswith("AUTH LOGIN"):
                auth_stage = 1
                writer.write(b"334 VXNlcm5hbWU6\r\n")  # Base64 'Username:'
                await writer.drain()
                continue

            if auth_stage == 1:
                auth_stage = 2
                writer.write(b"334 UGFzc3dvcmQ6\r\n")  # Base64 'Password:'
                await writer.drain()
                continue

            if auth_stage == 2:
                auth_stage = 0
                import base64
                try:
                    pwd = base64.b64decode(line_str).decode("utf-8")
                except Exception:
                    pwd = line_str
                if pwd == self.valid_pass:
                    writer.write(b"235 2.7.0 Authentication successful\r\n")
                else:
                    writer.write(b"535 5.7.8 Authentication credentials invalid\r\n")
                await writer.drain()
                continue

            if upper.startswith("MAIL FROM:"):
                mail_from = line_str[10:].strip().strip("<>")
                writer.write(b"250 2.1.0 Sender Ok\r\n")
                await writer.drain()
                continue

            if upper.startswith("RCPT TO:"):
                rcpt = line_str[8:].strip().strip("<>")
                rcpt_to.append(rcpt)
                writer.write(b"250 2.1.5 Recipient Ok\r\n")
                await writer.drain()
                continue

            if upper == "DATA":
                writer.write(b"354 Start mail input; end with <CRLF>.<CRLF>\r\n")
                await writer.drain()
                while True:
                    data_line = await reader.readline()
                    if not data_line:
                        break
                    if data_line in (b".\r\n", b".\n") or data_line.strip() == b".":
                        break
                    data_buffer.extend(data_line)

                self.received_messages.append({
                    "from": mail_from,
                    "to": list(rcpt_to),
                    "raw_data": data_buffer.decode("utf-8", errors="replace"),
                })
                data_buffer.clear()
                rcpt_to.clear()
                writer.write(b"250 2.0.0 Ok: queued\r\n")
                await writer.drain()
                continue

            if upper.startswith("RSET"):
                mail_from = ""
                rcpt_to.clear()
                data_buffer.clear()
                writer.write(b"250 2.0.0 Reset state\r\n")
                await writer.drain()
                continue

            writer.write(b"250 2.0.0 Ok\r\n")
            await writer.drain()

        writer.close()
        await writer.wait_closed()

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._handle_client, self.host, self.port)

    async def stop(self) -> None:
        if self.server:
            self.server.close()
            await self.server.wait_closed()


@pytest_asyncio.fixture
async def redis() -> Redis:
    """Provide connected Redis client."""
    return await get_redis_client()


@pytest_asyncio.fixture
async def mock_email() -> AsyncGenerator[MockEmailProvider, None]:
    """Provide mock email provider and reset afterwards."""
    provider = MockEmailProvider()
    email_service.set_provider(provider)
    yield provider
    provider.clear()
    email_service.set_provider(ConsoleEmailProvider())


# =============================================================================
# 1. Successful Real SMTP Delivery End-to-End Test
# =============================================================================
@pytest.mark.asyncio
async def test_successful_email_delivery_end_to_end_real_smtp(
    client: AsyncClient,
    redis: Redis,
) -> None:
    """Verify registration transmits a real email over a TCP socket to an RFC 5321 test mailbox."""
    smtp_server = ControlledSMTPServer(host="127.0.0.1", port=1025)
    await smtp_server.start()

    try:
        # Configure SMTP provider targeting our controlled test mailbox
        real_smtp_provider = SMTPEmailProvider(
            host="127.0.0.1",
            port=1025,
            use_tls=False,
            from_email="noreply@veridex.internal",
        )
        email_service.set_provider(real_smtp_provider)

        uid = uuid.uuid4().hex[:8]
        test_email = f"real_delivery_{uid}@example.com"
        password = "SecurePassword123!"

        # Register user
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": test_email,
                "display_name": f"Real Delivery User {uid}",
                "password": password,
                "password_confirm": password,
                "organization_name": f"Org {uid}",
            },
        )
        assert reg_resp.status_code == 201, f"Registration failed: {reg_resp.text}"
        data = reg_resp.json()
        assert data["email"] == test_email.lower()
        assert data["is_verified"] is False
        assert data["email_delivered"] is True

        # Assert real email was received by test mailbox over TCP
        assert len(smtp_server.received_messages) == 1
        received = smtp_server.received_messages[0]
        assert test_email.lower() in received["to"]
        raw_msg = received["raw_data"]

        import email
        parsed_email = email.message_from_string(raw_msg)
        body_parts = []
        for part in parsed_email.walk():
            if part.get_content_type() in ("text/plain", "text/html"):
                payload = part.get_payload(decode=True)
                if payload:
                    body_parts.append(payload.decode("utf-8", errors="replace"))
        decoded_body = "\n".join(body_parts)

        assert "VERIDEX" in decoded_body
        assert "verify your email address" in decoded_body.lower()

        # Extract token from the received email body
        import re
        match = re.search(r"token=([A-Za-z0-9_-]+)", decoded_body)
        assert match is not None, "Verification link with token not found in delivered email body"
        extracted_token = match.group(1)

        # Verify email using the extracted token
        verify_resp = await client.post(
            "/api/v1/auth/verify-email",
            json={"token": extracted_token},
        )
        assert verify_resp.status_code == 200

        # Login now succeeds
        login_resp = await client.post(
            "/api/v1/auth/login",
            data={"username": test_email, "password": password},
        )
        assert login_resp.status_code == 200
        assert "access_token" in login_resp.json()

    finally:
        await smtp_server.stop()
        email_service.set_provider(ConsoleEmailProvider())


# =============================================================================
# 2. SMTP Authentication Failure Test
# =============================================================================
@pytest.mark.asyncio
async def test_smtp_authentication_failure(client: AsyncClient) -> None:
    """Verify invalid SMTP credentials return truthful failure and do not leak passwords in logs/response."""
    smtp_server = ControlledSMTPServer(host="127.0.0.1", port=1026)
    smtp_server.require_auth = True
    smtp_server.valid_pass = "correct_secret"
    await smtp_server.start()

    try:
        bad_auth_provider = SMTPEmailProvider(
            host="127.0.0.1",
            port=1026,
            user="testuser",
            password="wrong_password_123",
            use_tls=False,
            from_email="noreply@veridex.internal",
        )
        email_service.set_provider(bad_auth_provider)

        uid = uuid.uuid4().hex[:8]
        test_email = f"bad_auth_{uid}@example.com"
        password = "SecurePassword123!"

        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": test_email,
                "display_name": f"Bad Auth User {uid}",
                "password": password,
                "password_confirm": password,
                "organization_name": f"Org {uid}",
            },
        )
        assert reg_resp.status_code == 201
        data = reg_resp.json()
        assert data["email_delivered"] is False
        assert "authentication failed" in data["email_delivery_message"].lower()
        # Verify passwords are never leaked in response
        assert "wrong_password_123" not in data["email_delivery_message"]
        assert "correct_secret" not in data["email_delivery_message"]

    finally:
        await smtp_server.stop()
        email_service.set_provider(ConsoleEmailProvider())


# =============================================================================
# 3. SMTP Connection Failure Test
# =============================================================================
@pytest.mark.asyncio
async def test_smtp_connection_failure(client: AsyncClient) -> None:
    """Verify unreachable SMTP server returns truthful connection error."""
    unreachable_provider = SMTPEmailProvider(
        host="127.0.0.1",
        port=65530,  # Unused port
        use_tls=False,
        timeout=2,
        from_email="noreply@veridex.internal",
    )
    email_service.set_provider(unreachable_provider)

    try:
        uid = uuid.uuid4().hex[:8]
        test_email = f"unreachable_{uid}@example.com"
        password = "SecurePassword123!"

        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": test_email,
                "display_name": f"Unreachable User {uid}",
                "password": password,
                "password_confirm": password,
                "organization_name": f"Org {uid}",
            },
        )
        assert reg_resp.status_code == 201
        data = reg_resp.json()
        assert data["email_delivered"] is False
        assert "could not connect" in data["email_delivery_message"].lower()

    finally:
        email_service.set_provider(ConsoleEmailProvider())


# =============================================================================
# 4. Expired Tokens Test
# =============================================================================
@pytest.mark.asyncio
async def test_expired_verification_token(client: AsyncClient, redis: Redis) -> None:
    """Verify expired token in Redis is rejected with HTTP 400."""
    fake_token = secrets.token_urlsafe(32)
    fake_user_id = str(uuid.uuid4())
    # Set with 1 second TTL
    await redis.setex(f"auth:verify_email:{fake_token}", 1, fake_user_id)
    await asyncio.sleep(1.2)

    resp = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": fake_token},
    )
    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"].lower() or "invalid" in resp.json()["detail"].lower()


# =============================================================================
# 5. Invalid Tokens Test
# =============================================================================
@pytest.mark.asyncio
async def test_invalid_verification_token(client: AsyncClient) -> None:
    """Verify completely bogus token is rejected with HTTP 400."""
    resp = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": "totally-bogus-token-xyz-1234567890"},
    )
    assert resp.status_code == 400
    assert "invalid" in resp.json()["detail"].lower()


# =============================================================================
# 6. Resend Verification Lifecycle & Token Rotation Test
# =============================================================================
@pytest.mark.asyncio
async def test_resend_verification_lifecycle(
    client: AsyncClient,
    mock_email: MockEmailProvider,
    redis: Redis,
) -> None:
    """Verify resend creates a new token, invalidates old token, and resets token cleanly."""
    uid = uuid.uuid4().hex[:8]
    test_email = f"resend_{uid}@example.com"
    password = "SecurePassword123!"

    # Register
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "display_name": f"Resend User {uid}",
            "password": password,
            "password_confirm": password,
            "organization_name": f"Org {uid}",
        },
    )
    assert reg_resp.status_code == 201
    user_id = reg_resp.json()["id"]

    msg1 = mock_email.get_last_message_for(test_email)
    assert msg1 is not None
    token1 = str(msg1.metadata.get("token"))

    # Clear cooldown in Redis to simulate time elapsed
    await redis.delete(f"auth:resend_cooldown:{user_id}")

    # Request Resend
    resend_resp = await client.post(
        "/api/v1/auth/resend-verification",
        json={"email": test_email},
    )
    assert resend_resp.status_code == 200

    msg2 = mock_email.get_last_message_for(test_email)
    assert msg2 is not None
    token2 = str(msg2.metadata.get("token"))
    assert token1 != token2, "Resend must generate a new token"

    # Attempt to verify with old token1 -> MUST fail
    old_verify = await client.post("/api/v1/auth/verify-email", json={"token": token1})
    assert old_verify.status_code == 400, "Old verification token must be invalidated upon resend"

    # Verify with new token2 -> MUST succeed
    new_verify = await client.post("/api/v1/auth/verify-email", json={"token": token2})
    assert new_verify.status_code == 200


# =============================================================================
# 7. Resend Verification Rate Limiting Cooldown Test
# =============================================================================
@pytest.mark.asyncio
async def test_resend_verification_rate_limiting_cooldown(
    client: AsyncClient,
    mock_email: MockEmailProvider,
    redis: Redis,
) -> None:
    """Verify immediate subsequent resend requests are rejected with HTTP 429."""
    uid = uuid.uuid4().hex[:8]
    test_email = f"cooldown_{uid}@example.com"
    password = "SecurePassword123!"

    # Register
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "display_name": f"Cooldown User {uid}",
            "password": password,
            "password_confirm": password,
            "organization_name": f"Org {uid}",
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["id"]

    # Clear initial cooldown from registration
    await redis.delete(f"auth:resend_cooldown:{user_id}")

    # First resend -> OK
    resend1 = await client.post("/api/v1/auth/resend-verification", json={"email": test_email})
    assert resend1.status_code == 200

    # Immediate second resend -> MUST return 429
    resend2 = await client.post("/api/v1/auth/resend-verification", json={"email": test_email})
    assert resend2.status_code == 429
    assert "please wait" in resend2.json()["detail"].lower()


# =============================================================================
# 8. Resend Verification for Already-Verified Account Test
# =============================================================================
@pytest.mark.asyncio
async def test_resend_already_verified_account(
    client: AsyncClient,
    mock_email: MockEmailProvider,
) -> None:
    """Verify requesting resend on an already-verified account returns HTTP 400."""
    uid = uuid.uuid4().hex[:8]
    test_email = f"already_verified_{uid}@example.com"
    password = "SecurePassword123!"

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "display_name": f"Verified User {uid}",
            "password": password,
            "password_confirm": password,
            "organization_name": f"Org {uid}",
        },
    )
    assert reg.status_code == 201

    msg = mock_email.get_last_message_for(test_email)
    assert msg is not None
    token = str(msg.metadata.get("token"))

    # Verify user
    await client.post("/api/v1/auth/verify-email", json={"token": token})

    # Resend for verified account
    resend = await client.post("/api/v1/auth/resend-verification", json={"email": test_email})
    assert resend.status_code == 400
    assert "already been verified" in resend.json()["detail"].lower()


# =============================================================================
# 9. Duplicate Account Registration Prevented Test
# =============================================================================
@pytest.mark.asyncio
async def test_duplicate_registration_prevented(client: AsyncClient, mock_email: MockEmailProvider) -> None:
    """Verify registering an already-registered email returns HTTP 409 Conflict."""
    uid = uuid.uuid4().hex[:8]
    test_email = f"duplicate_{uid}@example.com"
    password = "SecurePassword123!"

    reg1 = await client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "display_name": f"User One {uid}",
            "password": password,
            "password_confirm": password,
            "organization_name": f"Org {uid}",
        },
    )
    assert reg1.status_code == 201

    reg2 = await client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "display_name": f"User Two {uid}",
            "password": password,
            "password_confirm": password,
            "organization_name": f"Org {uid}",
        },
    )
    assert reg2.status_code == 409
    assert "already exists" in reg2.json()["detail"].lower()


# =============================================================================
# 10. No Secrets or Tokens in Logs Test
# =============================================================================
@pytest.mark.asyncio
async def test_no_secrets_or_tokens_in_logs(
    client: AsyncClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify registration and email dispatch never write tokens, passwords, or secrets to logs."""
    email_service.set_provider(ConsoleEmailProvider())
    caplog.set_level(logging.DEBUG)

    uid = uuid.uuid4().hex[:8]
    test_email = f"secret_check_{uid}@example.com"
    secret_pass = "SuperSecretPassword123!"

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "display_name": f"Secret Check User {uid}",
            "password": secret_pass,
            "password_confirm": secret_pass,
            "organization_name": f"Org {uid}",
        },
    )
    assert reg.status_code == 201

    # Check all captured log output
    full_log_text = caplog.text
    assert secret_pass not in full_log_text, "User password must never appear in logs"
    assert "password_hash" not in full_log_text
    assert "token=" not in full_log_text, "Verification token URL parameter must not appear in logs"
