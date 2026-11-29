"""Seed initial QA development data: default organization and five canonical role users."""

import asyncio
import logging
import os
import sys

# Ensure backend directory is in python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from app.auth.security import get_password_hash
from app.common.config import get_settings
from app.database.session import async_session_factory
from app.users.models import Organization, OrganizationStatus, Role, User, UserStatus

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("seed")

CANONICAL_QA_USERS = [
    {
        "email": "admin@veridex.internal",
        "display_name": "System Administrator",
        "role": Role.ADMIN,
        "password": "AdminPass123!",
    },
    {
        "email": "analyst@veridex.internal",
        "display_name": "Security Analyst",
        "role": Role.SECURITY_ANALYST,
        "password": "AdminPass123!",
    },
    {
        "email": "auditor@veridex.internal",
        "display_name": "Compliance Auditor",
        "role": Role.AUDITOR,
        "password": "AdminPass123!",
    },
    {
        "email": "operator@veridex.internal",
        "display_name": "Agent Operator",
        "role": Role.AGENT_OPERATOR,
        "password": "AdminPass123!",
    },
    {
        "email": "viewer@veridex.internal",
        "display_name": "Dashboard Viewer",
        "role": Role.VIEWER,
        "password": "AdminPass123!",
    },
]


async def seed_data() -> None:
    settings = get_settings()
    if settings.environment.lower() == "production" or os.getenv("VERIDEX_ENVIRONMENT", "").lower() == "production":
        raise RuntimeError("Refusing to seed QA accounts in production environment")

    async with async_session_factory() as session:
        # 1. Ensure Default Tenant Organization
        stmt = select(Organization).where(Organization.slug == "veridex-enterprise")
        result = await session.execute(stmt)
        org = result.scalar_one_or_none()

        if not org:
            org = Organization(
                name="Veridex Enterprise Tenant",
                slug="veridex-enterprise",
                status=OrganizationStatus.ACTIVE,
            )
            session.add(org)
            await session.commit()
            await session.refresh(org)
            logger.info("Created default organization: %s (%s)", org.name, org.id)
        else:
            logger.info("Default organization exists: %s (%s)", org.name, org.id)

        # 2. Ensure Five Canonical QA Users
        for u_data in CANONICAL_QA_USERS:
            stmt = select(User).where(User.email == u_data["email"])
            res = await session.execute(stmt)
            existing_user = res.scalar_one_or_none()

            pwd_hash = get_password_hash(u_data["password"])

            if not existing_user:
                new_user = User(
                    organization_id=org.id,
                    email=u_data["email"],
                    display_name=u_data["display_name"],
                    password_hash=pwd_hash,
                    role=u_data["role"],
                    status=UserStatus.ACTIVE,
                )
                session.add(new_user)
                logger.info("Created QA user: %s (%s)", u_data["email"], u_data["role"].value)
            else:
                existing_user.password_hash = pwd_hash
                existing_user.role = u_data["role"]
                existing_user.status = UserStatus.ACTIVE
                logger.info("Updated QA user credentials: %s (%s)", u_data["email"], u_data["role"].value)

        await session.commit()
        logger.info("All 5 canonical QA accounts verified and ready for testing!")


if __name__ == "__main__":
    asyncio.run(seed_data())

