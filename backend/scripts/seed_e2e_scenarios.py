"""Comprehensive E2E Scenario Seed Script for VERIDEX.

Seeds dual-tenant realistic enterprise data:
- Organization Alpha (Acme Financial Corp) and Organization Beta (Beta Logistics Global).
- 5 canonical accounts in Org Alpha + 3 canonical accounts in Org Beta (Password: Password123!).
- 3 realistic AI Agents in Org Alpha + 1 in Org Beta.
- 3 Governed Tools (with published v1.0.0 and draft versions) in Org Alpha + 1 in Org Beta.
- Policy definitions (Require Approval, Deny).
- Agent Runs and Tool Requests (Evaluations, Executions).
- 1 Pending Human Approval Request.
"""

import asyncio
import logging
import os
import sys
import uuid
from datetime import UTC, datetime

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

import app.risk.models  # noqa: F401
from app.agents.models import (
    Agent,
    AgentEnvironment,
    AgentRiskTier,
    AgentStatus,
    AgentVersion,
    AgentVersionStatus,
)
from app.auth.security import get_password_hash
from app.database.session import async_session_factory
from app.governance.models import (
    AgentRun,
    ApprovalRequest,
    ApprovalStatus,
    ExecutionStatus,
    GovernanceDecision,
    RunStatus,
    ToolExecution,
    ToolRequest,
    compute_arguments_hash,
)
from app.policies.models import (
    Policy,
    PolicyAction,
    PolicyStatus,
    PolicyType,
)
from app.tools.models import (
    AgentToolPermission,
    Tool,
    ToolAccessType,
    ToolApprovalRequirement,
    ToolDataClassification,
    ToolReversibility,
    ToolRiskLevel,
    ToolStatus,
    ToolVersion,
    ToolVersionStatus,
)
from app.users.models import Organization, OrganizationStatus, Role, User, UserStatus

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("seed_e2e")

DEFAULT_PASSWORD = "Password123!"  # noqa: S105


async def seed_e2e_scenarios() -> None:
    async with async_session_factory() as session:
        # --- 1. Organizations ---
        org_alpha = (
            await session.execute(select(Organization).where(Organization.slug == "org-alpha"))
        ).scalar_one_or_none()
        if not org_alpha:
            org_alpha = Organization(
                name="Acme Financial Corp",
                slug="org-alpha",
                status=OrganizationStatus.ACTIVE,
            )
            session.add(org_alpha)
            await session.commit()
            await session.refresh(org_alpha)

        org_beta = (
            await session.execute(select(Organization).where(Organization.slug == "org-beta"))
        ).scalar_one_or_none()
        if not org_beta:
            org_beta = Organization(
                name="Beta Logistics Global",
                slug="org-beta",
                status=OrganizationStatus.ACTIVE,
            )
            session.add(org_beta)
            await session.commit()
            await session.refresh(org_beta)

        logger.info("Organizations confirmed: Org Alpha (%s), Org Beta (%s)", org_alpha.id, org_beta.id)

        # --- 2. Users ---
        pwd_hash = get_password_hash(DEFAULT_PASSWORD)
        users_def = [
            # Org Alpha
            {
                "org": org_alpha,
                "email": "admin-alpha@veridex.internal",
                "name": "Alpha System Administrator",
                "role": Role.ADMIN,
            },
            {
                "org": org_alpha,
                "email": "analyst-alpha@veridex.internal",
                "name": "Alpha Security Analyst",
                "role": Role.SECURITY_ANALYST,
            },
            {
                "org": org_alpha,
                "email": "auditor-alpha@veridex.internal",
                "name": "Alpha Compliance Auditor",
                "role": Role.AUDITOR,
            },
            {
                "org": org_alpha,
                "email": "operator-alpha@veridex.internal",
                "name": "Alpha Agent Operator",
                "role": Role.AGENT_OPERATOR,
            },
            {
                "org": org_alpha,
                "email": "viewer-alpha@veridex.internal",
                "name": "Alpha Dashboard Viewer",
                "role": Role.VIEWER,
            },
            # Org Beta
            {
                "org": org_beta,
                "email": "admin-beta@veridex.internal",
                "name": "Beta System Administrator",
                "role": Role.ADMIN,
            },
            {
                "org": org_beta,
                "email": "operator-beta@veridex.internal",
                "name": "Beta Agent Operator",
                "role": Role.AGENT_OPERATOR,
            },
            {
                "org": org_beta,
                "email": "viewer-beta@veridex.internal",
                "name": "Beta Dashboard Viewer",
                "role": Role.VIEWER,
            },
        ]

        created_users: dict[str, User] = {}
        for u in users_def:
            usr = (await session.execute(select(User).where(User.email == u["email"]))).scalar_one_or_none()
            if not usr:
                usr = User(
                    organization_id=u["org"].id,
                    email=u["email"],
                    display_name=u["name"],
                    password_hash=pwd_hash,
                    role=u["role"],
                    status=UserStatus.ACTIVE,
                )
                session.add(usr)
                await session.commit()
                await session.refresh(usr)
            else:
                usr.password_hash = pwd_hash
                usr.role = u["role"]
                usr.status = UserStatus.ACTIVE
                await session.commit()
            created_users[u["email"]] = usr

        admin_alpha = created_users["admin-alpha@veridex.internal"]
        operator_alpha = created_users["operator-alpha@veridex.internal"]
        admin_beta = created_users["admin-beta@veridex.internal"]

        # --- 3. Governed Tools (Org Alpha) ---
        tools_def = [
            {
                "org_id": org_alpha.id,
                "name": "SQL Query Executor",
                "slug": "sql-query-executor",
                "desc": "Executes relational queries against audited production data lakes",
                "risk": ToolRiskLevel.HIGH,
                "access": ToolAccessType.WRITE,
                "reversibility": ToolReversibility.IRREVERSIBLE,
                "data": ToolDataClassification.RESTRICTED,
                "approval": ToolApprovalRequirement.REQUIRED,
                "versions": [
                    {
                        "version": "1.0.0",
                        "status": ToolVersionStatus.PUBLISHED,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "query": {"type": "string"},
                                "database": {"type": "string"},
                            },
                            "required": ["query"],
                        },
                    },
                    {
                        "version": "1.1.0-draft",
                        "status": ToolVersionStatus.DRAFT,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "query": {"type": "string"},
                                "dry_run": {"type": "boolean"},
                            },
                        },
                    },
                ],
            },
            {
                "org_id": org_alpha.id,
                "name": "S3 Cloud Storage Object Fetcher",
                "slug": "s3-object-fetcher",
                "desc": "Retrieves encrypted storage blobs and reports from AWS S3 / Cloud Storage",
                "risk": ToolRiskLevel.MEDIUM,
                "access": ToolAccessType.READ,
                "reversibility": ToolReversibility.REVERSIBLE,
                "data": ToolDataClassification.CONFIDENTIAL,
                "approval": ToolApprovalRequirement.OPTIONAL,
                "versions": [
                    {
                        "version": "1.0.0",
                        "status": ToolVersionStatus.PUBLISHED,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "bucket": {"type": "string"},
                                "key": {"type": "string"},
                            },
                            "required": ["bucket", "key"],
                        },
                    }
                ],
            },
            {
                "org_id": org_alpha.id,
                "name": "Slack Webhook Notifier",
                "slug": "slack-webhook-notifier",
                "desc": "Posts alerts and telemetry summaries to operations Slack channels",
                "risk": ToolRiskLevel.LOW,
                "access": ToolAccessType.WRITE,
                "reversibility": ToolReversibility.REVERSIBLE,
                "data": ToolDataClassification.INTERNAL,
                "approval": ToolApprovalRequirement.NOT_REQUIRED,
                "versions": [
                    {
                        "version": "1.0.0",
                        "status": ToolVersionStatus.PUBLISHED,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "channel": {"type": "string"},
                                "message": {"type": "string"},
                            },
                            "required": ["channel", "message"],
                        },
                    }
                ],
            },
            # Org Beta Tool
            {
                "org_id": org_beta.id,
                "name": "Beta ERP Connector",
                "slug": "beta-erp-connector",
                "desc": "Beta enterprise resource planning data connector",
                "risk": ToolRiskLevel.MEDIUM,
                "access": ToolAccessType.READ,
                "reversibility": ToolReversibility.REVERSIBLE,
                "data": ToolDataClassification.CONFIDENTIAL,
                "approval": ToolApprovalRequirement.NOT_REQUIRED,
                "versions": [
                    {
                        "version": "1.0.0",
                        "status": ToolVersionStatus.PUBLISHED,
                        "schema": {
                            "type": "object",
                            "properties": {"entity": {"type": "string"}},
                        },
                    }
                ],
            },
        ]

        seeded_tools: dict[str, Tool] = {}
        seeded_tool_versions: dict[str, ToolVersion] = {}

        for t_def in tools_def:
            t = (
                await session.execute(
                    select(Tool).where(Tool.organization_id == t_def["org_id"], Tool.slug == t_def["slug"])
                )
            ).scalar_one_or_none()
            if not t:
                t = Tool(
                    organization_id=t_def["org_id"],
                    name=t_def["name"],
                    slug=t_def["slug"],
                    description=t_def["desc"],
                    owner_user_id=admin_alpha.id if t_def["org_id"] == org_alpha.id else admin_beta.id,
                    status=ToolStatus.ACTIVE,
                    risk_level=t_def["risk"],
                    access_type=t_def["access"],
                    reversibility=t_def["reversibility"],
                    data_classification=t_def["data"],
                    approval_requirement=t_def["approval"],
                )
                session.add(t)
                await session.commit()
                await session.refresh(t)

            seeded_tools[t.slug] = t

            for v_def in t_def["versions"]:
                tv = (
                    await session.execute(
                        select(ToolVersion).where(
                            ToolVersion.tool_id == t.id,
                            ToolVersion.version == v_def["version"],
                        )
                    )
                ).scalar_one_or_none()
                if not tv:
                    tv = ToolVersion(
                        tool_id=t.id,
                        version=v_def["version"],
                        input_schema=v_def["schema"],
                        created_by=t.owner_user_id,
                        status=v_def["status"],
                    )
                    session.add(tv)
                    await session.commit()
                    await session.refresh(tv)
                seeded_tool_versions[f"{t.slug}:{v_def['version']}"] = tv

        # --- 4. AI Agents (Org Alpha & Beta) ---
        agents_def = [
            {
                "org_id": org_alpha.id,
                "owner_id": operator_alpha.id,
                "name": "Financial Portfolio Optimizer",
                "slug": "fin-portfolio-opt",
                "desc": "Autonomous financial analysis, algorithmic rebalancing, and risk assessment",
                "risk": AgentRiskTier.HIGH,
                "env": AgentEnvironment.PRODUCTION,
                "provider": "openai",
                "model": "gpt-4o",
                "status": AgentStatus.ACTIVE,
                "version": "1.0.0",
            },
            {
                "org_id": org_alpha.id,
                "owner_id": operator_alpha.id,
                "name": "Infrastructure Health Sentinel",
                "slug": "infra-sentinel",
                "desc": "Monitors multi-cluster health, nodes, and automated service recovery",
                "risk": AgentRiskTier.MEDIUM,
                "env": AgentEnvironment.STAGING,
                "provider": "anthropic",
                "model": "claude-3-5-sonnet",
                "status": AgentStatus.ACTIVE,
                "version": "1.0.0",
            },
            {
                "org_id": org_alpha.id,
                "owner_id": operator_alpha.id,
                "name": "Compliance Audit Assistant",
                "slug": "compliance-audit-bot",
                "desc": "Verifies governance adherence, regulatory logs, and telemetry consistency",
                "risk": AgentRiskTier.LOW,
                "env": AgentEnvironment.DEVELOPMENT,
                "provider": "google",
                "model": "gemini-1.5-pro",
                "status": AgentStatus.ACTIVE,
                "version": "0.1.0-draft",
            },
            # Org Beta Agent
            {
                "org_id": org_beta.id,
                "owner_id": admin_beta.id,
                "name": "Beta Supply Chain Agent",
                "slug": "beta-supply-chain",
                "desc": "Logistics and freight route planning optimizer for Org Beta",
                "risk": AgentRiskTier.MEDIUM,
                "env": AgentEnvironment.PRODUCTION,
                "provider": "openai",
                "model": "gpt-4o",
                "status": AgentStatus.ACTIVE,
                "version": "1.0.0",
            },
        ]

        seeded_agents: dict[str, Agent] = {}
        seeded_agent_versions: dict[str, AgentVersion] = {}

        for a_def in agents_def:
            ag = (
                await session.execute(
                    select(Agent).where(Agent.organization_id == a_def["org_id"], Agent.slug == a_def["slug"])
                )
            ).scalar_one_or_none()
            if not ag:
                ag = Agent(
                    organization_id=a_def["org_id"],
                    owner_user_id=a_def["owner_id"],
                    name=a_def["name"],
                    slug=a_def["slug"],
                    description=a_def["desc"],
                    status=a_def["status"],
                    environment=a_def["env"],
                    risk_tier=a_def["risk"],
                    model_provider=a_def["provider"],
                    model_name=a_def["model"],
                )
                session.add(ag)
                await session.commit()
                await session.refresh(ag)

            seeded_agents[ag.slug] = ag

            agv = (
                await session.execute(
                    select(AgentVersion).where(
                        AgentVersion.agent_id == ag.id,
                        AgentVersion.version == a_def["version"],
                    )
                )
            ).scalar_one_or_none()
            if not agv:
                agv = AgentVersion(
                    agent_id=ag.id,
                    version=a_def["version"],
                    model_provider=a_def["provider"],
                    model_name=a_def["model"],
                    created_by=a_def["owner_id"],
                    status=(
                        AgentVersionStatus.PUBLISHED
                        if "draft" not in a_def["version"]
                        else AgentVersionStatus.DRAFT
                    ),
                )
                session.add(agv)
                await session.commit()
                await session.refresh(agv)
            seeded_agent_versions[ag.slug] = agv

        # --- 5. Tool Permissions ---
        fin_agent = seeded_agents["fin-portfolio-opt"]
        sql_tool = seeded_tools["sql-query-executor"]
        s3_tool = seeded_tools["s3-object-fetcher"]
        slack_tool = seeded_tools["slack-webhook-notifier"]

        for t_target in [sql_tool, s3_tool, slack_tool]:
            perm = (
                await session.execute(
                    select(AgentToolPermission).where(
                        AgentToolPermission.agent_id == fin_agent.id,
                        AgentToolPermission.tool_id == t_target.id,
                    )
                )
            ).scalar_one_or_none()
            if not perm:
                session.add(
                    AgentToolPermission(
                        agent_id=fin_agent.id,
                        tool_id=t_target.id,
                        allowed=True,
                        created_by=admin_alpha.id,
                    )
                )
        await session.commit()

        # --- 6. Policies (Org Alpha) ---
        pol1 = (
            await session.execute(
                select(Policy).where(
                    Policy.organization_id == org_alpha.id,
                    Policy.slug == "sql-high-risk-guardrail",
                )
            )
        ).scalar_one_or_none()
        if not pol1:
            pol1 = Policy(
                organization_id=org_alpha.id,
                created_by_user_id=admin_alpha.id,
                name="High-Risk SQL Approval Guardrail",
                slug="sql-high-risk-guardrail",
                description="Requires human analyst approval for any direct database write invocations",
                policy_type=PolicyType.SECURITY,
                status=PolicyStatus.ACTIVE,
                priority=10,
                default_action=PolicyAction.REQUIRE_APPROVAL,
            )
            session.add(pol1)

        pol2 = (
            await session.execute(
                select(Policy).where(
                    Policy.organization_id == org_alpha.id,
                    Policy.slug == "fin-tx-shield",
                )
            )
        ).scalar_one_or_none()
        if not pol2:
            pol2 = Policy(
                organization_id=org_alpha.id,
                created_by_user_id=admin_alpha.id,
                name="Financial Transaction Shield",
                slug="fin-tx-shield",
                description="Denies unvetted external fund movement or irreversible asset disposal",
                policy_type=PolicyType.FINANCIAL,
                status=PolicyStatus.ACTIVE,
                priority=20,
                default_action=PolicyAction.DENY,
            )
            session.add(pol2)

        # Org Beta Policy
        pol_beta = (
            await session.execute(
                select(Policy).where(
                    Policy.organization_id == org_beta.id,
                    Policy.slug == "beta-isolation",
                )
            )
        ).scalar_one_or_none()
        if not pol_beta:
            pol_beta = Policy(
                organization_id=org_beta.id,
                created_by_user_id=admin_beta.id,
                name="Beta Data Isolation Policy",
                slug="beta-isolation",
                description="Enforces strict tenant boundary policies for Org Beta",
                policy_type=PolicyType.COMPLIANCE,
                status=PolicyStatus.ACTIVE,
                priority=100,
                default_action=PolicyAction.DENY,
            )
            session.add(pol_beta)
        await session.commit()

        # --- 7. Agent Runs (Org Alpha) ---
        run1 = (
            await session.execute(
                select(AgentRun).where(
                    AgentRun.organization_id == org_alpha.id,
                    AgentRun.input_prompt == "Execute portfolio rebalancing for Q4 2026",
                )
            )
        ).scalar_one_or_none()
        if not run1:
            now_dt = datetime.now(UTC)
            run1 = AgentRun(
                organization_id=org_alpha.id,
                agent_id=fin_agent.id,
                agent_version_id=seeded_agent_versions["fin-portfolio-opt"].id,
                user_id=operator_alpha.id,
                status=RunStatus.COMPLETED,
                environment="PRODUCTION",
                trace_id=f"trace-{uuid.uuid4().hex[:12]}",
                input_prompt="Execute portfolio rebalancing for Q4 2026",
                output_summary="Analyzed 42 equity assets; rebalance plan proposed awaiting write approvals.",
                started_at=now_dt,
                completed_at=now_dt,
            )
            session.add(run1)
            await session.commit()
            await session.refresh(run1)

        # --- 8. Tool Requests & Invocations ---
        # Request 1: Slack notification -> ALLOW & SUCCESS
        req1_args = {"channel": "#finance-ops", "message": "Portfolio rebalancing analysis completed for Q4."}
        slack_v1 = seeded_tool_versions["slack-webhook-notifier:1.0.0"]
        req1_hash = compute_arguments_hash(slack_v1.id, req1_args)

        req1 = (
            await session.execute(
                select(ToolRequest).where(
                    ToolRequest.organization_id == org_alpha.id,
                    ToolRequest.arguments_hash == req1_hash,
                )
            )
        ).scalar_one_or_none()
        if not req1:
            req1 = ToolRequest(
                run_id=run1.id,
                organization_id=org_alpha.id,
                agent_id=fin_agent.id,
                tool_id=slack_tool.id,
                tool_version_id=slack_v1.id,
                decision=GovernanceDecision.ALLOW,
                arguments=req1_args,
                arguments_hash=req1_hash,
                violation_codes=[],
                reason="Policy evaluated: Low risk communication tool allowed",
                environment="PRODUCTION",
                evaluated_at=datetime.now(UTC),
                evaluation_duration_ms=4.2,
            )
            session.add(req1)
            await session.commit()
            await session.refresh(req1)

            session.add(
                ToolExecution(
                    tool_request_id=req1.id,
                    status=ExecutionStatus.SUCCESS,
                    result={"status": "delivered", "message_id": "msg_99214"},
                )
            )
            await session.commit()

        # Request 2: SQL query execution -> REQUIRE_APPROVAL & Pending Approval Request
        req2_args = {
            "query": "UPDATE account_ledger SET rebalanced = true WHERE quarter = 'Q4_2026';",
            "database": "prod_financial_db",
        }
        sql_v1 = seeded_tool_versions["sql-query-executor:1.0.0"]
        req2_hash = compute_arguments_hash(sql_v1.id, req2_args)

        req2 = (
            await session.execute(
                select(ToolRequest).where(
                    ToolRequest.organization_id == org_alpha.id,
                    ToolRequest.arguments_hash == req2_hash,
                )
            )
        ).scalar_one_or_none()
        if not req2:
            req2 = ToolRequest(
                run_id=run1.id,
                organization_id=org_alpha.id,
                agent_id=fin_agent.id,
                tool_id=sql_tool.id,
                tool_version_id=sql_v1.id,
                decision=GovernanceDecision.REQUIRE_APPROVAL,
                arguments=req2_args,
                arguments_hash=req2_hash,
                violation_codes=["APPROVAL_REQUIRED", "IRREVERSIBLE_WRITE_RESTRICTION"],
                reason="Policy 'High-Risk SQL Approval Guardrail' triggered: irreversible database modification",
                environment="PRODUCTION",
                evaluated_at=datetime.now(UTC),
                evaluation_duration_ms=12.5,
            )
            session.add(req2)
            await session.commit()
            await session.refresh(req2)

            # Create the Pending ApprovalRequest
            appr = ApprovalRequest(
                tool_request_id=req2.id,
                organization_id=org_alpha.id,
                status=ApprovalStatus.PENDING,
                integrity_hash=req2_hash,
                requested_by_user_id=operator_alpha.id,
            )
            session.add(appr)
            await session.commit()

        logger.info("Successfully seeded dual-tenant realistic scenarios for Org Alpha and Org Beta!")


if __name__ == "__main__":
    asyncio.run(seed_e2e_scenarios())
