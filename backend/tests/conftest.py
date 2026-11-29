"""Test configuration and fixtures."""

import asyncio
import sys
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app


@pytest.fixture(scope="session", autouse=True)
def setup_event_loop_policy() -> None:
    """Ensure Windows uses the correct event loop policy to avoid teardown hangs."""
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest_asyncio.fixture(loop_scope="session", autouse=True)
async def cleanup_database() -> AsyncGenerator[None, None]:
    """Initialize database tables for testing and dispose engine afterwards."""
    import app.agents.models  # noqa: F401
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
