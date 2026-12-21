"""Test configuration, database safety guards, and fixtures."""

import asyncio
import os
import sys
from collections.abc import AsyncGenerator, Generator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

# ==============================================================================
# FAIL-CLOSED DATABASE & ENVIRONMENT SAFETY GUARDS
# ==============================================================================

DEFAULT_TEST_DATABASE_URL = "postgresql+asyncpg://veridex:veridex@localhost:5433/veridex_test"


def validate_test_database_safety(database_url: str, environment: str = "development") -> None:
    """Fail-closed safety guard for test database execution.

    Refuses execution if:
    1. Environment is 'production'.
    2. Database URL points to the normal development database ('veridex').
    3. Database URL points to a production or unapproved database name.
    4. Database name does not end with '_test' or match 'veridex_test'.
    """
    if environment.lower() == "production":
        raise RuntimeError(
            "CRITICAL SAFETY GUARD REJECTION: Test execution is strictly forbidden in 'production' environment."
        )

    # Sanitize and extract database name from URL
    cleaned_url = database_url.split("?")[0].rstrip("/")
    db_name = cleaned_url.split("/")[-1]

    # Explicit rejection of normal development database
    if db_name.lower() == "veridex":
        raise RuntimeError(
            "CRITICAL SAFETY GUARD REJECTION: Pytest is configured to use the normal development database 'veridex'. "
            "Tests must execute exclusively against the dedicated test database 'veridex_test'."
        )

    # Explicit rejection of production/forbidden database identifiers
    forbidden_db_names = {
        "veridex",
        "veridex_prod",
        "veridex_production",
        "production",
        "postgres",
        "master",
        "defaultdb",
    }
    if db_name.lower() in forbidden_db_names:
        raise RuntimeError(
            f"CRITICAL SAFETY GUARD REJECTION: Forbidden database name '{db_name}'. "
            "Tests cannot execute against development, system, or production databases."
        )

    # Approved test database verification
    # Must specifically be 'veridex_test' or end with '_test'
    if not (db_name.lower() == "veridex_test" or db_name.lower().endswith("_test")):
        raise RuntimeError(
            f"CRITICAL SAFETY GUARD REJECTION: Unapproved test database '{db_name}'. "
            "Test database name must be 'veridex_test' or end with '_test'."
        )


# Configure dedicated test environment BEFORE importing application modules
if "VERIDEX_DATABASE_URL" not in os.environ:
    os.environ["VERIDEX_DATABASE_URL"] = DEFAULT_TEST_DATABASE_URL

# Force test email provider
os.environ["VERIDEX_EMAIL_PROVIDER"] = "mock"

current_env = os.environ.get("VERIDEX_ENVIRONMENT", "development")
if current_env.lower() == "production":
    raise RuntimeError("CRITICAL SAFETY VIOLATION: Cannot run tests in production environment!")
os.environ["VERIDEX_ENVIRONMENT"] = "development"

# Validate database safety immediately at module load time
validate_test_database_safety(os.environ["VERIDEX_DATABASE_URL"], os.environ["VERIDEX_ENVIRONMENT"])

# Clear cached settings so get_settings() loads test environment variables
from app.common.config import get_settings  # noqa: E402

get_settings.cache_clear()
test_settings = get_settings()
validate_test_database_safety(test_settings.database_url, test_settings.environment)

# Now safe to import app
from app.main import app  # noqa: E402

# ==============================================================================
# PYTEST CONFIGURATION HOOKS
# ==============================================================================


def pytest_configure(config: pytest.Config) -> None:
    """Pre-run pytest hook: execute fail-closed safety checks before any test runs."""
    settings = get_settings()
    validate_test_database_safety(settings.database_url, settings.environment)


@pytest.fixture(scope="session", autouse=True)
def setup_event_loop_policy() -> None:
    """Ensure Windows uses the correct event loop policy to avoid teardown hangs."""
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


# ==============================================================================
# GLOBAL EMAIL MOCKING FIXTURES
# ==============================================================================


@pytest.fixture(autouse=True)
def global_mock_email() -> Generator[Any, None, None]:
    """Global autouse fixture ensuring NO real SMTP calls ever occur during pytest.

    Forces EmailService to use MockEmailProvider across all tests,
    clears captured messages between test invocations, and verifies safety assertions.
    """
    from app.common.email import MockEmailProvider, SMTPEmailProvider, email_service

    mock_provider = MockEmailProvider()
    email_service.set_provider(mock_provider)

    # Active safety assertions: prove MockEmailProvider is active and SMTPEmailProvider is absent
    active_provider = email_service.get_provider()
    assert isinstance(active_provider, MockEmailProvider), (
        f"CRITICAL SAFETY VIOLATION: MockEmailProvider expected, but found {type(active_provider).__name__}"
    )
    assert not isinstance(active_provider, SMTPEmailProvider), (
        "CRITICAL SAFETY VIOLATION: SMTPEmailProvider must NEVER be active during test execution!"
    )

    yield mock_provider

    mock_provider.clear()


@pytest.fixture
def mock_email(global_mock_email: Any) -> Any:
    """Convenience alias for tests declaring `mock_email` fixture."""
    return global_mock_email


# ==============================================================================
# DATABASE FIXTURES
# ==============================================================================


@pytest_asyncio.fixture(loop_scope="session", autouse=True)
async def cleanup_database() -> AsyncGenerator[None, None]:
    """Initialize database tables for testing in dedicated test database and dispose engine afterwards."""
    settings = get_settings()
    validate_test_database_safety(settings.database_url, settings.environment)

    import app.agents.models  # noqa: F401
    import app.audit.models  # noqa: F401
    import app.governance.models  # noqa: F401
    import app.policies.models  # noqa: F401
    import app.risk.models  # noqa: F401
    import app.tools.models  # noqa: F401
    import app.users.models  # noqa: F401
    from app.database.base import Base
    from app.database.session import engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield

    await engine.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def client() -> AsyncGenerator[AsyncClient, None]:
    """Async test client for the FastAPI application."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture(loop_scope="session")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Database session fixture."""
    from app.database.session import async_session_factory

    async with async_session_factory() as session:
        yield session
