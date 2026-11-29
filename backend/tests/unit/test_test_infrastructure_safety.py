"""Unit tests validating test infrastructure isolation, database safety guards, and mock email safety."""

import asyncio
import os
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.config import get_settings
from app.common.email import EmailMessage, MockEmailProvider, SMTPEmailProvider, email_service
from tests.conftest import validate_test_database_safety


# ==============================================================================
# 1. DATABASE SAFETY GUARD VALIDATION
# ==============================================================================


def test_database_safety_guard_rejects_development_database() -> None:
    """Safety guard must fail-closed if configured with the development database 'veridex'."""
    dev_url = "postgresql+asyncpg://veridex:veridex@localhost:5433/veridex"
    with pytest.raises(RuntimeError, match="Pytest is configured to use the normal development database 'veridex'"):
        validate_test_database_safety(dev_url, environment="development")


def test_database_safety_guard_rejects_production_environment() -> None:
    """Safety guard must fail-closed if environment is production."""
    test_url = "postgresql+asyncpg://veridex:veridex@localhost:5433/veridex_test"
    with pytest.raises(RuntimeError, match="strictly forbidden in 'production' environment"):
        validate_test_database_safety(test_url, environment="production")


@pytest.mark.parametrize(
    "unapproved_url,expected_pattern",
    [
        ("postgresql+asyncpg://veridex:veridex@localhost:5433/postgres", "Forbidden database name"),
        ("postgresql+asyncpg://veridex:veridex@localhost:5433/production", "Forbidden database name"),
        ("postgresql+asyncpg://veridex:veridex@localhost:5433/master", "Forbidden database name"),
        ("postgresql+asyncpg://veridex:veridex@localhost:5433/custom_db", "Unapproved test database"),
        ("postgresql+asyncpg://veridex:veridex@localhost:5433/staging_db", "Unapproved test database"),
    ],
)
def test_database_safety_guard_rejects_unapproved_databases(unapproved_url: str, expected_pattern: str) -> None:
    """Safety guard must reject any database name not matching 'veridex_test' or ending in '_test'."""
    with pytest.raises(RuntimeError, match=expected_pattern):
        validate_test_database_safety(unapproved_url, environment="development")


def test_database_safety_guard_accepts_approved_test_database() -> None:
    """Safety guard must accept approved test databases."""
    approved_url = "postgresql+asyncpg://veridex:veridex@localhost:5433/veridex_test"
    # Should not raise
    validate_test_database_safety(approved_url, environment="development")

    custom_approved = "postgresql+asyncpg://veridex:veridex@localhost:5433/isolated_worker_test"
    validate_test_database_safety(custom_approved, environment="development")


# ==============================================================================
# 2. RUNTIME ACTIVE DATABASE ISOLATION VERIFICATION
# ==============================================================================


@pytest.mark.asyncio
async def test_active_runtime_connected_to_dedicated_test_database(db_session: AsyncSession) -> None:
    """Verify that pytest runtime sessions are genuinely connected to 'veridex_test'."""
    settings = get_settings()
    # 1. Assert settings point to test database
    assert settings.database_url.split("?")[0].rstrip("/").endswith("/veridex_test")

    # 2. Query actual PostgreSQL server for the current connected database name
    res = await db_session.execute(text("SELECT current_database();"))
    connected_db = res.scalar()
    assert connected_db == "veridex_test", (
        f"CRITICAL VIOLATION: Expected connection to 'veridex_test', but connected to '{connected_db}'!"
    )


# ==============================================================================
# 3. GLOBAL MOCK EMAIL AUTOUSE & SMTP ISOLATION VERIFICATION
# ==============================================================================


@pytest.mark.asyncio
async def test_global_mock_email_autouse_intercepts_dispatch() -> None:
    """Verify all emails dispatched during tests are captured in-memory and not sent to SMTP."""
    provider = email_service.get_provider()

    # 1. Assert active provider is MockEmailProvider and NOT SMTPEmailProvider
    assert isinstance(provider, MockEmailProvider)
    assert not isinstance(provider, SMTPEmailProvider)

    # 2. Dispatch a test message
    msg = EmailMessage(
        to="safety_test@example.com",
        subject="Safety Verification",
        html_body="<p>Test</p>",
        text_body="Test",
    )
    result = await provider.send_email(msg)

    # 3. Assert capture
    assert result.success is True
    assert len(provider.sent_messages) >= 1
    assert provider.sent_messages[-1].to == "safety_test@example.com"


# ==============================================================================
# 4. INDEPENDENT SESSIONS & CONCURRENCY READINESS
# ==============================================================================


@pytest.mark.asyncio
async def test_independent_sessions_and_row_locking_readiness() -> None:
    """Prove that multiple independent sessions can connect to veridex_test concurrently."""
    from app.database.session import async_session_factory

    async with async_session_factory() as session1, async_session_factory() as session2:
        # Both sessions query the database independently
        res1 = await session1.execute(text("SELECT 1;"))
        res2 = await session2.execute(text("SELECT 2;"))
        assert res1.scalar() == 1
        assert res2.scalar() == 2

        # Verify transaction isolation by testing savepoint / advisory lock behavior
        lock_res = await session1.execute(text("SELECT pg_try_advisory_lock(99999);"))
        assert lock_res.scalar() is True

        # Session 2 tries same advisory lock -> should return False (already held by session 1)
        lock_res2 = await session2.execute(text("SELECT pg_try_advisory_lock(99999);"))
        assert lock_res2.scalar() is False

        # Session 1 releases advisory lock
        unlock_res = await session1.execute(text("SELECT pg_advisory_unlock(99999);"))
        assert unlock_res.scalar() is True
