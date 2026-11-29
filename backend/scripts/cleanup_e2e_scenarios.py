"""Clean up seeded E2E dual-tenant scenarios from VERIDEX database.

Safely deletes Organization Alpha (org-alpha) and Organization Beta (org-beta)
and all their cascading foreign-key records (agents, tools, policies, runs, approvals, users).
Preserves the default tenant (veridex-enterprise) and any other test data.
"""

import asyncio
import logging
import os
import sys

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from app.database.session import async_session_factory
from app.users.models import Organization

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("cleanup_e2e")


async def cleanup_e2e_scenarios() -> None:
    async with async_session_factory() as session:
        for slug in ["org-alpha", "org-beta"]:
            org = (
                await session.execute(select(Organization).where(Organization.slug == slug))
            ).scalar_one_or_none()
            if org:
                logger.info("Deleting seeded organization: %s (%s)", org.name, org.slug)
                await session.delete(org)
            else:
                logger.info("Organization %s does not exist; skipping.", slug)

        await session.commit()
        logger.info("E2E scenarios cleanup completed successfully!")


if __name__ == "__main__":
    asyncio.run(cleanup_e2e_scenarios())
