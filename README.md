<div align="center">

# VERIDEX

### AI Agent Governance, Security, Audit & Observability Platform

**A governance control plane for making AI-agent tool execution explicit, policy-controlled, observable, and auditable.**

[![Backend](https://img.shields.io/badge/Backend-FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Frontend](https://img.shields.io/badge/Frontend-Next.js-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![Database](https://img.shields.io/badge/Database-PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Cache](https://img.shields.io/badge/Cache-Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white)](https://redis.io/)
[![Status](https://img.shields.io/badge/Project-Active%20Development-blue?style=for-the-badge)](#26-current-implementation-status)

**Govern the action. Validate the decision. Preserve the evidence.**

</div>

---

### Quick Navigation & Project Status
- **Current Verified Milestone:** **v0.9.8** (Released: 29 November 2026) · Test Isolation Baseline: `94750ab`
- **Authoritative Progress & Audit:** See [PROJECT_STATUS.md](PROJECT_STATUS.md) for full phase completion records, historical verification metrics, and the baseline re-alignment report.
- **Quick Start:** Jump directly to [19. Local Development Setup](#19-local-development-setup) to launch supporting Docker infrastructure and run the platform locally in minutes.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Why VERIDEX?](#2-why-veridex)
3. [Core Design Principles](#3-core-design-principles)
4. [Platform Capabilities](#4-platform-capabilities)
5. [System Architecture](#5-system-architecture)
6. [Governed Tool-Execution Lifecycle](#6-governed-tool-execution-lifecycle)
7. [Governance and Policy Engine](#7-governance-and-policy-engine)
8. [Risk Assessment and Human Approval](#8-risk-assessment-and-human-approval)
9. [Identity, Organizations and RBAC](#9-identity-organizations-and-rbac)
10. [Agent and Tool Registry](#10-agent-and-tool-registry)
11. [Audit, Forensics and Observability](#11-audit-forensics-and-observability)
12. [Web Application](#12-web-application)
13. [Technology Stack](#13-technology-stack)
14. [Backend Architecture](#14-backend-architecture)
15. [Frontend Architecture](#15-frontend-architecture)
16. [Data and Persistence](#16-data-and-persistence)
17. [API Surface](#17-api-surface)
18. [Repository Structure](#18-repository-structure)
19. [Local Development Setup](#19-local-development-setup)
20. [Configuration and Secrets](#20-configuration-and-secrets)
21. [Database Migrations](#21-database-migrations)
22. [Testing and Quality Assurance](#22-testing-and-quality-assurance)
23. [CI and Engineering Quality Gates](#23-ci-and-engineering-quality-gates)
24. [Security Model and Threat Boundaries](#24-security-model-and-threat-boundaries)
25. [Deployment and Operations](#25-deployment-and-operations)
26. [Current Implementation Status](#26-current-implementation-status)
27. [Known Limitations and Roadmap](#27-known-limitations-and-roadmap)
28. [Contributing](#28-contributing)
29. [License](#29-license)
30. [Disclaimer](#30-disclaimer)

---

## 1. Project Overview

**VERIDEX** is an AI-agent governance, security, audit, and observability platform. It provides a controlled, deterministic layer between an AI agent and the tools or external actions that the agent requests to execute.

As autonomous AI agents gain the ability to call APIs, retrieve private data, interact with enterprise services, and initiate state-changing operations, organizations require more than probabilistic model-level safeguards. They need a consistent, zero-trust mechanism to register agents and tools, define explicit permissions, validate invocation schemas, evaluate deterministic policies, require human approval for sensitive actions, and retain structured evidence of every decision.

VERIDEX addresses this control-plane challenge.

Rather than acting as a general-purpose autonomous agent or replacing agent frameworks (such as LangChain, AutoGen, or CrewAI), VERIDEX focuses specifically on governing tool invocation. Every request is systematically evaluated against registered identities, explicit permissions, declarative policy rules, input contracts, risk signals, and approval workflows before an execution decision is made.

### Project at a Glance

| Attribute | Description |
|---|---|
| **Project** | VERIDEX |
| **Domain** | AI Agent Governance, Application Security, Audit, and Observability |
| **Product Category** | AI-agent governance and tool-execution control plane |
| **Current Milestone** | **v0.9.8** (Released: 29 November 2026) · Test Isolation Baseline: `94750ab` |
| **Backend** | Python 3.12+, FastAPI, SQLAlchemy 2.0 (asyncio), Pydantic v2 |
| **Frontend** | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4 |
| **Database** | PostgreSQL 16 (Relational persistence) |
| **Cache / Queue** | Redis 7 (Token invalidation, session caching) |
| **Telemetry** | OpenTelemetry SDK, OpenTelemetry Collector, Jaeger UI |
| **API Style** | Versioned REST API (`/api/v1/*`) |
| **Identity Model** | Users, organizations, memberships, and five canonical RBAC roles |
| **Governance Model** | Default-deny permissions, deterministic AST policy evaluation, four-vector risk calculation |
| **Execution Model** | Registered tools with bounded, trusted execution handlers |
| **Project Status** | Active local development milestone; production hardening remains |

### What VERIDEX Is

- A centralized control plane for intercepting and governing requests to invoke registered tools.
- A registry for managing agents, tools, permissions, and versioned policies.
- A deterministic policy-evaluation engine that can allow, deny, or gate requests.
- A workflow engine for quantitative risk assessment and human-in-the-loop (HITL) approval.
- An operational workbench for reviewing runs, audit logs, forensics, and governance analytics.
- A multi-tenant platform with organization-scoped role-based access control.

### What VERIDEX Is Not

- It is **not** itself an autonomous general-purpose AI agent.
- It does **not** make arbitrary external code or unverified agent frameworks safe merely by proxying traffic.
- It does **not** guarantee that an upstream LLM, tool, or prompt is inherently free from vulnerabilities or model drift.
- It should **not** be described as a certified compliance platform (SOC 2, ISO 42001, EU AI Act) or enterprise-ready security perimeter without independent organizational verification.

---

## 2. Why VERIDEX?

An AI agent can produce a well-reasoned response and still execute an inappropriate, dangerous, or unauthorized action. The risk multiplies when agents are granted tool-calling capabilities that touch live databases, cloud infrastructure, financial APIs, or customer communications.

A dedicated governance layer must answer critical operational questions before execution occurs:

- Which agent is making this request, and who delegated the task?
- Is the agent registered and active?
- Is the requested tool registered and approved?
- Has this agent been explicitly granted permission to invoke this specific tool?
- Do the runtime arguments satisfy the tool's strict JSON Schema input contract?
- Which organization-level and system-level policies apply to this invocation?
- What is the quantitative risk score across tool impact, data sensitivity, agent history, and runtime context?
- Is human approval required before execution can proceed?
- Exactly what decision was reached, and why?
- What verifiable evidence is preserved for subsequent compliance or security forensics?

VERIDEX organizes these concerns into a unified, deterministic workflow.

| Governance Challenge | VERIDEX Capability |
|---|---|
| **Unknown or Unmanaged Agents** | Agent registration, versioning, and lifecycle state management (`DRAFT`, `ACTIVE`, `DEPRECATED`, `ARCHIVED`) |
| **Uncontrolled Tool Discovery** | Catalog of registered tools with explicit risk classification and input contracts |
| **Implicit or Transitive Trust** | Strict default-deny permission matrix (`AgentToolPermission`) |
| **Malformed or Dangerous Arguments** | Strict JSON Schema parameter validation prior to execution |
| **Inconsistent Model Decisions** | Deterministic, safe AST policy evaluation in application code |
| **Irreversible Operations** | Quantitative risk engine with five-stage precedence and HITL approval queue |
| **Limited Accountability** | Comprehensive queryable audit records linking agent, tool, policy, and execution telemetry |
| **Blind Execution Paths** | Distributed OpenTelemetry tracing with p50/p95/p99 latency percentiles |
| **Multi-Tenant Collaboration** | Multi-user onboarding with personal workspaces, secure invitations, and five-role RBAC |

---

## 3. Core Design Principles

### 3.1 Default Deny
A tool invocation is never trusted simply because an agent requested it. Access must be explicitly granted through an administrative permission record. A missing or unrecognized permission is treated as a rejection, returning an immediate HTTP 403 / DENY outcome.

### 3.2 Policy Before Execution
Every request must pass through identity resolution, permission checks, schema validation, policy evaluation, and risk gating before any tool execution handler is called. Execution never occurs speculatively or concurrently with evaluation.

### 3.3 Deterministic Governance
Where security decisions are made, they must be executed by explicit, deterministic, and testable code. Large Language Models may assist with semantic classification or reasoning, but LLM outputs never directly authorize access, evaluate policies, or grant permissions.

### 3.4 Least Privilege
Agents receive only the specific tool permissions required for their documented function. Similarly, user accounts receive organization-scoped roles with minimal necessary permissions.

### 3.5 Human Oversight for Sensitive Operations
Actions that exceed configured risk thresholds or match specific policy rules are held in an interactive review queue. Approval is an explicit administrative action, not an assumption.

### 3.6 Evidence and Traceability
Governance decisions, execution outcomes, evaluated policies, and request hashes are retained for operational review. In the current implementation, every evaluated request creates a persistent `ToolRequest` record containing a deterministic SHA-256 hash of the invocation parameters. This record provides a reliable historical event log, but should not be described as a cryptographically tamper-evident hash chain or immutable ledger unless such an external mechanism is independently implemented and verified.

### 3.7 Honest System Boundaries
A control plane can govern only the requests that pass through its interface. Direct external network calls, unregistered tools, stolen credentials, and host-level compromises require independent infrastructure-level controls.

---

## 4. Platform Capabilities

| Capability | Maturity Level | Purpose & Code Realization |
|---|:---:|---|
| **Agent Registry** | **Implemented & Tested** | Maintain an inventory of AI agents, track versions, and manage lifecycle states in `backend/app/agents/`. |
| **Tool Registry** | **Implemented & Tested** | Maintain catalog of governed tools, risk tiers, reversibility, and input contracts in `backend/app/tools/`. |
| **Permission Management** | **Implemented & Tested** | Enforce explicit many-to-many agent-to-tool authorization mappings via `AgentToolPermission`. |
| **Input Validation** | **Implemented & Tested** | Validate runtime tool arguments against published JSON Schema definitions prior to policy evaluation. |
| **Deterministic Policy Engine** | **Implemented & Tested** | Evaluate versioned declarative rules using a safe AST condition evaluator in `backend/app/policies/`. |
| **Quantitative Risk Engine** | **Implemented & Tested** | Compute four-vector scores (Tool, Data, Agent, Context) with 5-stage precedence in `backend/app/risk/`. |
| **HITL Approval Workflow** | **Implemented & Tested** | Route high-risk executions to an interactive human review queue in `backend/app/approvals/`. |
| **Controlled Tool Execution** | **Implemented & Tested** | Dispatch permitted invocations to bounded registered handlers in `backend/app/governance/executor.py`. |
| **Run & Forensics Management** | **Implemented & Tested** | Record full lifecycle telemetry, timing, and outcomes for tool executions in `backend/app/governance/`. |
| **Audit Log Querying** | **Implemented & Tested** | Queryable governance history over `ToolRequest` records with SHA-256 argument digests via `/api/v1/audit/logs`. |
| **Governance Analytics** | **Implemented & Tested** | Compute latency percentiles (p50/p95/p99) and decision distributions via `backend/app/analytics/`. |
| **Organization Management** | **Implemented & Tested** | Personal workspaces, multi-user memberships, and tenant-isolated data partitioning in `backend/app/users/`. |
| **Role-Based Access Control** | **Implemented & Tested** | Five-tier role model (`ADMIN`, `SECURITY_ANALYST`, `AUDITOR`, `AGENT_OPERATOR`, `VIEWER`) across backend and Next.js Edge Middleware. |
| **Distributed Telemetry** | **Implemented & Tested** | OpenTelemetry spans across FastAPI endpoints and database transactions exported to Jaeger. |
| **Developer CLI** | **Partially Implemented** | Typer administrative CLI in `backend/app/cli.py` with 7 registered commands: `dev` and `test` are functional; `seed`, `verify-audit`, `simulate-attack`, `run-demo`, and `eval` are stubs. |
| **Dynamic Security Detection**| **Planned / Stub** | Module placeholder in `backend/app/security/` (`__init__.py` only; heuristic detection rules not yet implemented). |
| **Incident Management** | **Planned / Stub** | Module placeholder in `backend/app/incidents/` (`__init__.py` only; incident tracking workflows not yet implemented). |

---

## 5. System Architecture

VERIDEX is structured as an asynchronous backend service paired with a Next.js SecOps web application and supporting database/telemetry infrastructure.

### 5.1 High-Level Architecture

```mermaid
flowchart TB
    USER(["User / Organization Member"])

    subgraph FRONTEND["PRESENTATION LAYER"]
        WEB["Next.js Web Application"]
        DASH["Dashboard and Analytics"]
        ADMIN["Agents • Tools • Policies"]
        REVIEW["Approvals • Runs • Audit"]
        ORG["Organization • Users • Settings"]
    end

    subgraph BACKEND["APPLICATION API — FASTAPI"]
        API["Versioned REST API"]
        AUTH["Authentication and Session Controls"]
        RBAC["Organization-scoped RBAC"]
        REG["Agent and Tool Registry"]
        GOV["Governance Orchestration"]
    end

    subgraph CONTROL["GOVERNANCE CONTROL PLANE"]
        PERM["Permission Evaluation"]
        SCHEMA["Input / Schema Validation"]
        POLICY["Deterministic Policy Engine"]
        RISK["Risk Assessment"]
        APPROVAL["Human Approval Workflow"]
        DECISION{"Execution Decision"}
    end

    subgraph EXECUTION["CONTROLLED EXECUTION"]
        DISPATCH["Registered Tool Dispatcher"]
        HANDLERS["Trusted Registered Handlers"]
        RESULT["Execution Result"]
    end

    subgraph DATA["PERSISTENCE AND TELEMETRY"]
        PG[("PostgreSQL")]
        REDIS[("Redis")]
        AUDIT["Audit and Run Records"]
        OTEL["OpenTelemetry Components"]
    end

    USER --> WEB
    WEB --> DASH
    WEB --> ADMIN
    WEB --> REVIEW
    WEB --> ORG
    DASH --> API
    ADMIN --> API
    REVIEW --> API
    ORG --> API
    API --> AUTH
    AUTH --> RBAC
    RBAC --> REG
    REG --> GOV
    GOV --> PERM
    PERM --> SCHEMA
    SCHEMA --> POLICY
    POLICY --> RISK
    RISK --> APPROVAL
    APPROVAL --> DECISION
    DECISION -->|Allowed| DISPATCH
    DECISION -->|Denied / Pending| AUDIT
    DISPATCH --> HANDLERS
    HANDLERS --> RESULT
    RESULT --> AUDIT
    AUTH <--> PG
    REG <--> PG
    GOV <--> PG
    GOV <--> REDIS
    AUDIT --> PG
    API -. telemetry .-> OTEL
    GOV -. telemetry .-> OTEL
```

*This diagram illustrates logical architectural boundaries. In development, the backend runs as a unified FastAPI process, the web application runs on Next.js, and dependencies run in Docker.*

### 5.2 Layer Responsibilities

| Layer | Primary Responsibilities |
|---|---|
| **Web Application** | 14 responsive views for administration, analytics, policy authoring, approvals, and forensics. |
| **Edge Middleware** | Evaluates session tokens, prevents unauthenticated access, and enforces role route guards at `frontend/src/middleware.ts`. |
| **API Layer** | Exposes versioned endpoints (`/api/v1/*`), handles OAuth2 authentication, and orchestrates domain services. |
| **Governance Engine** | Executes sequential pre-execution checks: identity, permissions, schema, policy AST, risk scoring, and approvals. |
| **Execution Dispatcher** | Routes permitted requests to registered execution handlers while capturing execution latency and errors. |
| **Persistence** | Manages relational tables in PostgreSQL via async SQLAlchemy 2.0 with Alembic schema migrations. |
| **Cache & State** | Redis 7 manages token revocation lists and temporary session caching. |
| **Telemetry** | OpenTelemetry Collector and Jaeger export distributed traces across gateway requests. |

### 5.3 Request Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Agent
    participant API as VERIDEX API
    participant Registry as Registry
    participant Permission as Permission Layer
    participant Validator as Schema Validation
    participant Policy as Policy Engine
    participant Risk as Risk Assessment
    participant Approval as Approval Workflow
    participant Tool as Registered Tool Handler
    participant Audit as Persistence / Audit

    Agent->>API: Submit tool invocation request
    API->>Registry: Resolve agent and tool
    Registry-->>API: Registration metadata
    API->>Permission: Check explicit permission
    Permission-->>API: Permission decision
    API->>Validator: Validate arguments
    Validator-->>API: Validation result
    API->>Policy: Evaluate applicable policies
    Policy-->>API: Policy decision and reasons
    API->>Risk: Assess invocation risk
    Risk-->>API: Risk result
    API->>Approval: Determine approval requirement
    Approval-->>API: Approved / pending / not required
    alt Invocation is eligible
        API->>Tool: Dispatch to registered handler
        Tool-->>API: Execution result
    else Denied or awaiting approval
        API-->>Agent: Governance decision
    end
    API->>Audit: Persist relevant request and decision records
    API-->>Agent: Return status and result
```

---

## 6. Governed Tool-Execution Lifecycle

A governed tool invocation follows a strict, deterministic sequence of evaluation stages in `backend/app/governance/service.py`:

1. **Stage 1: Foundational Validation**
   - **Agent Validation:** Confirms the agent exists in the authenticated organization and holds `AgentStatus.ACTIVE`.
   - **Tool Validation:** Confirms the requested tool exists in the organization and holds `ToolStatus.ACTIVE`.
   - **ToolVersion Validation:** Confirms the version exists and is `ToolVersionStatus.PUBLISHED`.
   - **Permission Check:** Confirms an active `AgentToolPermission` record exists. Missing permissions immediately return `DENY`.
   - **Input Schema Validation:** Validates arguments against `tool_version.input_schema` using `jsonschema`.
2. **Stage 2: Quantitative Risk Engine Pre-Check**
   - Calculates the four-vector composite risk score ($0 \dots 100$).
   - If `risk_score >= deny_threshold` (default 90), evaluation immediately aborts with `DENY` (`CRITICAL_RISK_THRESHOLD_EXCEEDED`).
3. **Stage 3: Declarative Policy Engine Evaluation**
   - Active policies are evaluated in priority order (`priority ASC, created_at ASC`).
   - If any policy triggers `PolicyAction.DENY`, the request is immediately rejected (`DENY` always wins).
4. **Stage 4: Approval Synthesis**
   - Triggers `GovernanceDecision.REQUIRE_APPROVAL` if:
     - The Policy Engine requested `REQUIRE_APPROVAL`, OR
     - `risk_score >= approval_threshold` (default 60), OR
     - Tool metadata requires approval (`ToolApprovalRequirement.REQUIRED`), OR
     - Tool risk level is `CRITICAL`, OR
     - Tool performs `IRREVERSIBLE WRITE` operations, OR
     - Tool operates on `RESTRICTED` data classification.
5. **Stage 5: Final Eligibility & Execution Dispatch**
   - If all checks pass cleanly, returns `GovernanceDecision.ALLOW`.
   - If `ALLOW` (or when approved via the HITL queue), dispatches execution to `ToolExecutor.execute()`.
   - Records execution status (`PENDING`, `RUNNING`, `SUCCESS`, `FAILED`, `TIMED_OUT`) and saves the `ToolRequest` event.

### Conceptual State Model

```mermaid
stateDiagram-v2
    [*] --> Received
    Received --> Resolved
    Resolved --> Rejected: Unknown / inactive resource
    Resolved --> PermissionCheck
    PermissionCheck --> Rejected: Permission denied
    PermissionCheck --> Validation
    Validation --> Rejected: Invalid arguments
    Validation --> PolicyEvaluation
    PolicyEvaluation --> Rejected: Policy denied
    PolicyEvaluation --> RiskAssessment
    RiskAssessment --> ApprovalPending: Human review required
    RiskAssessment --> Eligible: No approval required
    ApprovalPending --> Eligible: Approved
    ApprovalPending --> Rejected: Rejected / expired
    Eligible --> Executing
    Executing --> Succeeded
    Executing --> Failed
    Rejected --> [*]
    Succeeded --> [*]
    Failed --> [*]
```

---

## 7. Governance and Policy Engine

The policy engine operates in compiled Python code, completely independent of upstream LLM non-determinism.

### 7.1 Governance Inputs
- **Identity Context:** Agent ID, model family, organization ID, requesting user session.
- **Resource Context:** Tool slug, version, execution type, data sensitivity classification.
- **Payload Context:** Invocation parameters validated against JSON Schema.
- **Environment Context:** Environment tag (`development`, `staging`, `production`), time of day, client IP.

### 7.2 Safe AST Evaluation
Policies are defined as declarative JSON/YAML structures containing boolean condition trees. The engine evaluates conditions using a restricted Abstract Syntax Tree (AST) parser in `backend/app/policies/evaluator.py` that explicitly disallows arbitrary Python code execution, eval calls, or unapproved builtin lookups.

### 7.3 Multi-Tier Precedence & Decision Rules
Policies are sorted and evaluated in priority order (`Policy.priority.asc(), Policy.created_at.asc()`):
- **Precedence 1:** `DENY` always wins over any other policy action.
- **Precedence 2:** `REQUIRE_APPROVAL` wins over `ALLOW`.
- **Precedence 3:** `ALLOW` applies only if no higher-precedence rule objects.

---

## 8. Risk Assessment and Human Approval

### 8.1 Quantitative Four-Vector Risk Scoring
In `backend/app/risk/service.py`, composite risk scores ($0 \dots 100$) are calculated from four distinct vectors:
- **Tool Vector (35% Weight — `DEFAULT_WEIGHT_TOOL = 0.35`):** Evaluates tool risk level (`LOW`=10, `MEDIUM`=35, `HIGH`=70, `CRITICAL`=95), access type (`READ`=0, `WRITE`=30), and reversibility (`REVERSIBLE`=0, `IRREVERSIBLE`=40).
- **Data Vector (25% Weight — `DEFAULT_WEIGHT_DATA = 0.25`):** Evaluates data sensitivity classification (`PUBLIC`=0, `INTERNAL`=25, `CONFIDENTIAL`=60, `RESTRICTED`=100).
- **Agent Vector (20% Weight — `DEFAULT_WEIGHT_AGENT = 0.20`):** Evaluates agent baseline risk tier (`LOW`=15, `MEDIUM`=40, `HIGH`=75, `CRITICAL`=95) adjusted by historical violation rates.
- **Context Vector (20% Weight — `DEFAULT_WEIGHT_CONTEXT = 0.20`):** Evaluates execution environment points (`DEVELOPMENT`=5, `STAGING`=15, `PRODUCTION`=30) and dynamic argument heuristics.

### 8.2 Five-Stage Precedence Resolution
1. **System Override:** Platform-wide critical safety locks.
2. **Policy Override:** Explicit score assigned by an active declarative policy rule.
3. **Critical Floor:** Guarantees that tools flagged as critical or irreversible cannot be scored below minimum safety thresholds.
4. **Tool Base Score:** Default risk baseline declared in the tool registry.
5. **Dynamic Heuristics:** Parameter-specific adjustments (e.g., elevated scores for force flags or large transaction values).

### 8.3 Human Approval Queue
Tool requests resulting in `REQUIRE_APPROVAL` are suspended and assigned a pending record in `backend/app/approvals/`. Authorized reviewers (`ADMIN` or `SECURITY_ANALYST`) can inspect the full request payload, evaluated policy reasons, and risk signals before approving or rejecting the execution. Requests that exceed their timeout threshold transition automatically to `EXPIRED`.

---

## 9. Identity, Organizations and RBAC

VERIDEX supports multi-tenant isolation, organization workspaces, and a five-tier Role-Based Access Control model.

### 9.1 Multi-User Onboarding Modes
- **Individual Self-Registration:** Users registering without an invitation token receive a dedicated personal Organization workspace and are granted the organizational `ADMIN` role.
- **Admin Invitation Workflow:** Existing administrators issue invitations to new users with a designated target role (`SECURITY_ANALYST`, `AUDITOR`, `AGENT_OPERATOR`, or `VIEWER`).

### 9.2 Invitation Security Lifecycle
- **Cryptographic Token Handling:** 32-byte secure random tokens (`secrets.token_urlsafe(32)`) are generated; only their SHA-256 digest is stored in PostgreSQL.
- **Single-Use Redemption:** Invitations are marked `ACCEPTED` upon registration; replay attempts return HTTP 400.
- **Pessimistic Row Locking:** Invitation acceptance executes inside a PostgreSQL transaction using `SELECT ... FOR UPDATE` to eliminate race conditions under concurrent redemption requests.
- **Token Rotation on Resend:** Triggering an invitation resend rotates the token, resets the 7-day expiration window, and immediately invalidates previous links.
- **Revocation Safety:** Administrators can revoke pending invitations; revoked invitations cannot be accepted.
- **Tenant Binding:** Invitations are strictly bound to the inviting organization; invitees cannot manipulate their assigned role or organization during acceptance.

### 9.3 Canonical Roles & Permission Matrix

| Role | Default Landing Route | Frontend Page Permissions | Authoritative Backend Privileges |
|---|:---:|---|---|
| **`ADMIN`** | `/dashboard` | All 14 platform views including `/settings`, `/users`, `/organization`. | Full CRUD across all organization entities, policies, tools, agents, invitations, and settings. |
| **`SECURITY_ANALYST`** | `/dashboard` | All routes **except** `/settings`. | Review approvals, simulate policies, inspect risk scores, access forensics. Cannot edit users or tenant settings. |
| **`AUDITOR`** | `/dashboard` | All routes **except** `/settings`. Read-only user/org views. | Strictly read-only access to audit logs, historical runs, active policies, and compliance evidence. |
| **`AGENT_OPERATOR`** | `/runs` | `/runs`, `/forensics`, `/approvals`, `/agents`, `/tools`, `/policies`, `/risk`. | Create agent runs, submit tool requests, review operational approvals. No access to dashboard, analytics, or users. |
| **`VIEWER`** | `/policies` | `/policies`, `/risk`, `/agents`, `/tools`. Redirected from all other routes to `/403`. | Strictly read-only visibility into registered platform configurations. Cannot trigger executions or view tenant telemetry. |

---

## 10. Agent and Tool Registry

### 10.1 Agent Registry
- Registers agents with metadata: name, slug, description, model family, organization ID.
- Manages versioned agent definitions with distinct lifecycle states (`DRAFT`, `ACTIVE`, `DEPRECATED`, `ARCHIVED`).
- Only agents in the `ACTIVE` state are eligible to request tool invocations through the gateway.

### 10.2 Tool Registry
- Defines governed tools with JSON Schema parameter specifications, execution types, and risk metadata.
- Captures operational characteristics: reversibility (boolean), risk level (`LOW` to `CRITICAL`), and data classification.
- Rejects unvalidated parameters before policy evaluation occurs.

### 10.3 Permission Model
- Governed via the `AgentToolPermission` join table.
- Strict default-deny architecture: an active agent with zero permission bindings cannot discover or execute any tools.

### 10.4 Execution Boundaries & Exact Tool Handlers
The platform dispatches executions to bounded coroutine handlers registered in `backend/app/governance/executor.py`:
- `math-calculator` (alias `calculator`): Safe arithmetic operations (`add`, `subtract`, `multiply`, `divide`) with division-by-zero validation.
- `echo`: Parameter reflection handler used for gateway and parameter validation tests.
- `system-status`: Diagnostic health check returning service operational state and latency telemetry.
- `data-lookup`: Bounded dictionary retrieval simulating read-only data access.
- `slow-operation`: Bounded async sleep handler used for validating execution timeout trapping.

*(Note: The platform executes only explicitly registered internal handlers; it does not currently execute arbitrary user-submitted Python code, arbitrary shell scripts, or untrusted code in an unconstrained environment).*

---

## 11. Audit, Forensics and Observability

### 11.1 Audit Logging
- Every evaluated request creates a persistent `ToolRequest` record capturing the evaluated decision, timestamp, duration, violation codes, and client identity.
- Audit logs are queryable via `GET /api/v1/audit/logs`, filterable by decision, severity, time window, and search terms.
- Stores a SHA-256 digest of the invocation arguments (`arguments_hash = compute_arguments_hash(tool_version_id, arguments)`) for parameter integrity checks.

### 11.2 Audit Integrity Boundary
The repository audit confirmed that the current audit API queries `ToolRequest` records and exposes an `arguments_hash`. The codebase does **not** currently implement a cryptographic hash-chained ledger, Merkle tree, or database-level write-once-read-many (WORM) triggers. The presence of audit records should not be presented as proof of an immutable blockchain or tamper-proof audit chain.

### 11.3 OpenTelemetry Observability
- Backend endpoints and SQLAlchemy async database queries are instrumented using the OpenTelemetry Python SDK.
- Traces are exported via OTLP (gRPC/HTTP) to an OpenTelemetry Collector and visualizable in Jaeger (`http://localhost:16686`).
- Telemetry captures evaluation latency, tool execution time, and database query durations.

---

## 12. Web Application

Built with **Next.js 16.3.7** (App Router), **React 19.2.8**, and **Tailwind CSS 4**.

### 12.1 Operational Views (14 Views)
- **`/dashboard`:** Executive SecOps overview of decision volumes, risk distributions, and recent alerts.
- **`/analytics`:** Deep governance analytics with p50, p95, and p99 latency percentiles and throughput trends.
- **`/policies`:** Declarative policy rule authoring, condition tree builders, and policy simulation workbenches.
- **`/approvals`:** Interactive review queue for suspended tool executions awaiting human sign-off.
- **`/risk`:** Quantitative risk engine configuration, four-vector weights, and threshold controls.
- **`/agents`:** Agent registry workbench for managing agent versions and lifecycle states.
- **`/tools`:** Tool catalog workbench for managing parameter schemas and risk tiers.
- **`/runs`:** Execution run history and session monitoring.
- **`/forensics`:** Detailed execution forensics, parameter inspection, and violation timelines.
- **`/audit-logs`:** Unified compliance audit log viewer with filtering and hash inspection.
- **`/organization`:** Tenant profile and organizational workspace management.
- **`/users`:** Member directory, role assignments, and invitation dispatch management.
- **`/settings`:** Platform security policies, cache invalidation, and telemetry settings (Admin only).
- **`/profile`:** Current authenticated user profile, session details, and password management.

### 12.2 Edge Middleware Route Protection
`frontend/src/middleware.ts` runs on the Next.js Edge runtime, decrypting session cookies and enforcing the five-role permission matrix before page rendering. Unauthorized access attempts are redirected to `/403?path=...`.

---

## 13. Technology Stack

Exact verified versions across the VERIDEX repository:

| Layer | Component | Version | Role in VERIDEX |
|---|---|---|---|
| **Backend Runtime** | Python | `>=3.12, <3.14` | Core backend programming language. |
| **API Framework** | FastAPI | `>=0.115.0, <1.0` | Asynchronous REST API routing and OpenAPI generation. |
| **Data Validation** | Pydantic / Pydantic Settings | `>=2.9.0, <2.11.0` | Schema validation and environment variable parsing. |
| **ORM / Data Access** | SQLAlchemy (Asyncio) | `2.0.35` | Async transactional database interface. |
| **Database Driver** | asyncpg | `>=0.30.0, <1.0` | High-performance asynchronous PostgreSQL driver. |
| **Schema Migrations** | Alembic | `>=1.14.0, <2.0` | Relational database schema versioning. |
| **Primary Database** | PostgreSQL | `16-alpine` | Durable relational persistence. |
| **Cache & State** | Redis | `7-alpine` (client `5.2.0`) | Session invalidation and token caching. |
| **Frontend Framework**| Next.js (App Router) | `16.3.7` | Server-rendered React application and Edge Middleware. |
| **UI Library** | React | `19.2.8` | Declarative user interface components. |
| **Styling** | Tailwind CSS | `^4.0.0` | Utility-first responsive design system. |
| **Language (Web)** | TypeScript | `^5.0.0` | Type-safe frontend client development. |
| **Distributed Tracing**| OpenTelemetry SDK | `>=1.27.0, <2.0` | Gateway and database query span instrumentation. |
| **Trace Explorer** | Jaeger | `latest` (`all-in-one`) | Visual distributed trace waterfall interface. |
| **CLI Framework** | Typer / Rich | `0.13.0` / `13.9.0` | Developer command-line interface formatting. |
| **Testing** | Pytest / pytest-asyncio | `8.3.0` / `0.24.0` | Unit, integration, and security test harnesses. |
| **Static Analysis** | Ruff / Mypy / Bandit | Ruff `0.7.0`, Mypy `1.13.0` | Code formatting, strict type checks, AST security linting. |

---

## 14. Backend Architecture

The backend is organized into modular feature domains:

```text
backend/app/
├── agents/        # Agent models, schemas, and lifecycle service
├── ai/            # Pluggable AI provider abstraction (Mock / OpenAI)
├── analytics/     # AnalyticsService, metric queries, percentile calculations
├── api/v1/        # FastAPI router aggregation and versioned endpoints
├── approvals/     # Approval request models, state machine, and service
├── audit/         # Audit package (exposes /api/v1/audit querying ToolRequests)
├── auth/          # Password hashing, JWT creation, OAuth2 dependencies
├── cli.py         # Typer CLI application entrypoint
├── common/        # Global config, logging, email service, Redis client
├── database/      # Async engine, sessionmaker, and Base model
├── governance/    # Governance Gateway pipeline, models, and ToolExecutor
├── incidents/     # Security incident management (stub module)
├── main.py        # Application factory, CORS, lifespan startup/shutdown hooks
├── policies/      # Policy models, versioning, and safe AST condition evaluator
├── risk/          # Four-vector risk scoring and 5-stage precedence resolution
├── security/      # Security detection rules (stub module)
├── telemetry/     # OpenTelemetry setup and tracer helpers
├── tools/         # Tool registry, schemas, and AgentToolPermission models
└── users/         # User, Organization, and Invitation models & services
```

---

## 15. Frontend Architecture

The frontend uses Next.js App Router with strict client/server boundary separation:

```text
frontend/src/
├── app/           # 14 App Router views (dashboard, analytics, policies, etc.)
├── components/    # Reusable design system components (buttons, tables, modals)
├── features/      # Domain workbenches (policy builders, risk visualizers)
├── hooks/         # Custom React hooks (session management, telemetry)
├── lib/           # Session encryption, API client, permission matrices
├── middleware.ts  # Edge middleware enforcing authentication and RBAC
└── types/         # TypeScript interfaces and API response contracts
```

---

## 16. Data and Persistence

PostgreSQL 16 serves as the authoritative persistence store. Data models enforce tenant isolation via mandatory `organization_id` foreign keys:

- **Identity & Access:** `users`, `organizations`, `invitations`.
- **Registries:** `agents`, `agent_versions`, `tools`, `tool_versions`, `agent_tool_permissions`.
- **Governance:** `tool_requests`, `tool_executions`, `approvals`.
- **Policies & Risk:** `policies`, `policy_versions`, `risk_profiles`, `risk_assessments`.

Alembic manages migrations. The migration chain comprises 9 linear revisions with a single head (`a71d8e2c3b4f`).

---

## 17. API Surface

The backend exposes a comprehensive REST API under `/api/v1`:

| API Router | Route Prefix | Primary Functions |
|---|---|---|
| **Health** | `/api/v1` | Service health (`/health`) and dependency readiness (`/ready`). |
| **Authentication** | `/api/v1/auth` | Login, token refresh, logout, registration, password management, public invitation verification. |
| **Users** | `/api/v1/users` | User management, profile updates, invitation creation, listing, resend, and revocation. |
| **Organizations** | `/api/v1/organizations` | Workspace profile and organizational metadata. |
| **Agents** | `/api/v1/agents` | Agent registration, version publication, lifecycle state updates. |
| **Tools** | `/api/v1/tools` | Tool catalog, parameter schemas, explicit agent-tool permission bindings. |
| **Governance** | `/api/v1/governance` | Tool invocation evaluation, decision generation, execution triggering. |
| **Policies** | `/api/v1/policies` | Policy creation, versioning, AST condition evaluation, simulation. |
| **Risk** | `/api/v1/risk` | Quantitative risk evaluation, weight calibration, dynamic heuristics. |
| **Runs** | `/api/v1/runs` | Execution run tracking, session status, error inspection. |
| **Audit** | `/api/v1/audit` | Filterable query endpoint (`/logs`) across recorded governance decisions. |
| **Analytics** | `/api/v1/analytics` | Latency percentiles, decision volume distributions, anomaly telemetry. |

---

## 18. Repository Structure

```text
veridex/
├── backend/
│   ├── alembic/                   # Database migrations (linear head: a71d8e2c3b4f)
│   │   └── versions/
│   ├── app/
│   │   ├── agents/                # Agent registry models, schemas, and service
│   │   ├── ai/                    # Pluggable AI provider abstraction (Mock / OpenAI)
│   │   ├── analytics/             # Governance analytics service and metric aggregations
│   │   ├── api/
│   │   │   └── v1/                # Versioned REST API routers (/api/v1/*)
│   │   ├── approvals/             # HITL approval workflow models and service
│   │   ├── audit/                 # Audit module (queries ToolRequest records)
│   │   ├── auth/                  # Authentication, JWT handling, security dependencies
│   │   ├── cli.py                 # Administrative CLI entrypoint (Typer)
│   │   ├── common/                # Global config, logging, email service, Redis client
│   │   ├── database/              # Async SQLAlchemy engine and base models
│   │   ├── governance/            # Governance Gateway pipeline and ToolExecutor
│   │   ├── incidents/             # Security incident management (stub)
│   │   ├── main.py                # FastAPI application factory and lifespan hooks
│   │   ├── policies/              # Policy models, versioning, AST condition evaluator
│   │   ├── risk/                  # Four-vector scoring and 5-stage risk precedence
│   │   ├── security/              # Security detection rules (stub)
│   │   ├── telemetry/             # OpenTelemetry setup and tracer helpers
│   │   ├── tools/                 # Tool registry, schemas, and agent-tool permissions
│   │   └── users/                 # User, Organization, and Invitation models & services
│   ├── tests/
│   │   ├── e2e/                   # End-to-end integration test suites
│   │   ├── integration/           # API and service integration tests
│   │   ├── security/              # RBAC and tenant isolation security tests
│   │   ├── unit/                  # Domain unit tests and infrastructure safety tests
│   │   └── conftest.py            # Fail-closed test DB guard and mock email fixtures
│   └── pyproject.toml             # Backend dependencies, Ruff, Mypy, and Pytest configuration
├── docker/                        # Dedicated container Dockerfiles (backend, frontend)
├── docs/                          # Architecture specifications, operational runbooks, quality reports
├── frontend/
│   ├── src/
│   │   ├── app/                   # Next.js App Router views (14 dashboard views)
│   │   ├── components/            # Reusable UI components and design system
│   │   ├── features/              # Domain-specific workbenches (policies, risk, agents)
│   │   ├── hooks/                 # Custom React hooks (session, telemetry)
│   │   ├── lib/                   # Session encryption, API client, permission matrices
│   │   ├── middleware.ts          # Edge middleware enforcing authentication and RBAC
│   │   └── types/                 # TypeScript interfaces and schemas
│   └── package.json               # Frontend dependencies and test scripts
├── otel/                          # OpenTelemetry Collector configuration YAML
├── .env.example                   # Baseline environment variable template
├── docker-compose.yml             # Development container orchestration
├── Makefile                       # CI and Linux command helper targets
├── PROJECT_STATUS.md              # Authoritative milestone status, audit, and roadmap
└── README.md                      # Primary project orientation and documentation
```

---

## 19. Local Development Setup

### 19.1 Quick Start Summary (5 Minutes)
1. Ensure Docker Desktop is running.
2. Clone repository and copy environment variables: `cp .env.example .env`.
3. Start dependencies: `docker compose up postgres redis otel-collector jaeger -d`.
4. Install backend (`pip install -e ".[dev]"`), run migrations (`alembic upgrade head`), and start server.
5. In another shell: `cd frontend && npm install && npm run dev`.
6. Open [http://localhost:3000](http://localhost:3000).

---

### 19.2 Prerequisites
- **Git** (v2.40+)
- **Python** `3.12` or `3.13` (64-bit)
- **Node.js** `v20.x` LTS, `v22.x` LTS, or `v24.x`
- **Docker & Docker Compose** (Docker Desktop v24+)

### 19.3 Clone the Repository
```bash
git clone https://github.com/SiddarthThota/veridex.git
cd veridex
```

### 19.4 Start Supporting Infrastructure
Start PostgreSQL, Redis, the OpenTelemetry Collector, and Jaeger in Docker:
```bash
docker compose up postgres redis otel-collector jaeger -d
```

*Port Mapping Note:* In development, PostgreSQL is mapped to host port **`5433`** (`5433:5432` in container) to prevent conflicts with local host PostgreSQL installations.

### 19.5 Backend Setup & Database Migrations

#### Windows PowerShell:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"

# Apply database migrations to the development database
python -m alembic upgrade head

# Start FastAPI development server
python -m uvicorn app.main:app --reload --port 8000
```

#### Linux / macOS:
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"

# Apply database migrations to the development database
python -m alembic upgrade head

# Start FastAPI development server
python -m uvicorn app.main:app --reload --port 8000
```

### 19.6 Frontend Setup
In a separate terminal:
```bash
cd frontend
npm install
npm run dev
```
*(Note: In local development, use `npm install`. The CI pipeline uses `npm ci` to enforce lockfile reproducibility).*

### 19.7 Local Service Endpoints

| Service | Local Address | Purpose |
|---|---|---|
| **Frontend Workbench** | [http://localhost:3000](http://localhost:3000) | Next.js SecOps user interface |
| **Backend API Root** | [http://localhost:8000](http://localhost:8000) | FastAPI application root |
| **Interactive API Docs**| [http://localhost:8000/docs](http://localhost:8000/docs) | Swagger UI (development mode only) |
| **ReDoc API Reference** | [http://localhost:8000/redoc](http://localhost:8000/redoc) | Alternative OpenAPI documentation |
| **Health Check** | [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health) | Service health check |
| **Readiness Check** | [http://localhost:8000/api/v1/ready](http://localhost:8000/api/v1/ready) | PostgreSQL and Redis connectivity check |
| **Jaeger Trace Viewer** | [http://localhost:16686](http://localhost:16686) | Distributed OpenTelemetry trace waterfall |
| **PostgreSQL (Local)** | `localhost:5433` | Development database port |
| **Redis (Local)** | `localhost:6379` | Cache and session state |

---

## 20. Configuration and Secrets

Configuration is managed via environment variables and parsed by Pydantic Settings in `backend/app/common/config.py`.

### 20.1 Core Settings
- `VERIDEX_DATABASE_URL`: Asynchronous connection string (default: `postgresql+asyncpg://veridex:veridex@localhost:5433/veridex`).
- `VERIDEX_REDIS_URL`: Redis connection URL (`redis://localhost:6379/0`).
- `VERIDEX_ENVIRONMENT`: `development`, `staging`, or `production`.
- `VERIDEX_SECRET_KEY`: JWT signing key ($\ge 32$ characters in production).
- `VERIDEX_EMAIL_PROVIDER`: `console` (logs to stdout in local dev), `mock` (in-memory for tests), or `smtp` (production relay).
- `NEXT_PUBLIC_API_URL`: Browser-accessible backend URL (`http://localhost:8000`).

### 20.2 Production Startup Assertions (SEC-05)
When `VERIDEX_ENVIRONMENT=production`, the application lifespan handler in `backend/app/main.py` enforces fail-closed assertions:
- Aborts if `VERIDEX_DEBUG=true`.
- Aborts if `VERIDEX_SECRET_KEY` is shorter than 32 characters or matches known placeholder strings (`CHANGE-ME-IN-PRODUCTION-...`, `dev-secret-key-...`, `test-secret-key`, `secret`).

---

## 21. Database Migrations

Alembic manages schema evolution from `backend/alembic/`:

```bash
# View migration history
alembic history

# View current database revision
alembic current

# Apply pending migrations
alembic upgrade head

# Generate a new migration revision
alembic revision --autogenerate -m "describe_schema_change"
```

The migration tree currently contains 9 linear revisions culminating in `a71d8e2c3b4f_add_invitations_table.py`.

---

## 22. Testing and Quality Assurance

VERIDEX maintains strict separation between development and testing environments.

### 22.1 Test Infrastructure Safety Guards
- **Dedicated Test Database:** Tests run exclusively against `veridex_test`.
- **Fail-Closed Safety Guard:** `validate_test_database_safety()` in `backend/tests/conftest.py` inspects the active database URL in `pytest_configure` and raises a fatal `RuntimeError` if pointed at production, system, or the normal development database (`veridex`).
- **Global Mock Email Provider:** Session-wide fixture `global_mock_email` intercepts all email dispatches, asserts that `SMTPEmailProvider` is never instantiated during tests, and captures messages in an in-memory test sink.

### 22.2 Historical Reported Test Results (Phase 9.8 Baseline)
During the Phase 9.8 verification milestone, the automated test suite reported:
- **Backend Regression Suite:** 264 passed in 42.18s (`pytest tests/ -v`).
- **Invitation Lifecycle Security Suite:** 12 passed in `test_invitation_lifecycle_security.py` covering duplicate prevention, token rotation, replay protection, row locking, and tenant isolation.
- **Test Infrastructure Safety Suite:** 11 passed in `test_test_infrastructure_safety.py` validating fail-closed guard rules and mock email capture.
- **Frontend Quality:** 10 integration test scripts executed successfully; `npm run build` succeeded with zero TypeScript or ESLint errors.
- **Static Analysis:** Ruff passed with 0 linting errors; Mypy passed strict type validation.

*(Note: These figures represent verified historical milestone execution reports; contributors must re-run tests locally to verify their active working tree).*

### 22.3 Verification Commands

```bash
# Backend (from backend/ directory)
python -m pytest tests/ -v --tb=short
python -m ruff check app/ tests/
python -m mypy app/
python -m bandit -r app/ -c pyproject.toml

# Frontend (from frontend/ directory)
npm run lint
npx tsc --noEmit
npm test
npm run build
```

---

## 23. CI and Engineering Quality Gates

The GitHub Actions workflow (`.github/workflows/ci.yml`) enforces automated quality gates on every push and pull request to `main` across four dedicated jobs:

| CI Job | Runner & Services | Executed Quality Steps |
|---|---|---|
| **`backend-test`** | `ubuntu-latest`<br>Services: `postgres:16-alpine` (db: `veridex_test`), `redis:7-alpine` | 1. Python 3.13 setup & dependency install (`pip install -e ".[dev]"`).<br>2. Ruff linting check (`ruff check app/ tests/`).<br>3. Mypy type check (`mypy app/ --ignore-missing-imports`).<br>4. Pytest test suite with code coverage (`pytest tests/ --cov=app`). |
| **`backend-security`** | `ubuntu-latest` | 1. Python 3.13 setup.<br>2. Bandit AST security scan (`bandit -r app/ -f json -o bandit-report.json`).<br>3. Security report artifact upload. |
| **`frontend-check`** | `ubuntu-latest` | 1. Node.js 22 setup & `npm ci`.<br>2. ESLint check (`npm run lint`).<br>3. TypeScript compilation check (`npx tsc --noEmit`).<br>4. Production build validation (`npm run build`).<br>5. Frontend test suite execution (`npm test`). |
| **`docker-build`** | `ubuntu-latest` | 1. Backend Docker image build (`docker build -f docker/backend.Dockerfile ./backend`).<br>2. Frontend Docker image build (`docker build -f docker/frontend.Dockerfile ./frontend`). |

---

## 24. Security Model and Threat Boundaries

### 24.1 Verified Security Controls
- **Deterministic Gateway:** Security logic is executed by compiled code; generative models never evaluate their own access.
- **Default-Deny Authorization:** Agents have zero tool access until explicitly granted.
- **Tenant Isolation:** All data records are partitioned by `organization_id`; cross-tenant requests return enumeration-resistant 404s.
- **Pessimistic Concurrency Locking:** Invitation acceptance and state transitions use PostgreSQL `SELECT ... FOR UPDATE` row locks.
- **Test Isolation Guard:** Fail-closed guard prevents tests from touching development or production data.

### 24.2 Implementation Boundaries & Stubs
The repository audit revealed that:
- `backend/app/security/` and `backend/app/incidents/` are currently empty module stubs (`__init__.py`). Prompt-injection heuristics and incident response workflows are planned but not yet implemented.
- The audit log queries `ToolRequest` records with `arguments_hash`. A full cryptographic, hash-chained tamper-evident ledger has not yet been built.
- Legacy documentation files (`SECURITY.md`, `THREAT_MODEL.md`, `API_GUIDE.md`) contain early placeholders requiring future completion.

---

## 25. Deployment and Operations

The repository currently provides Docker Compose for local development and observability. Production deployment requires independent infrastructure preparation:

### Production Readiness Checklist
- [ ] Configure external secret management (AWS Secrets Manager, HashiCorp Vault).
- [ ] Rotate `VERIDEX_SECRET_KEY` to a random $\ge 32$-byte cryptographic secret.
- [ ] Set `VERIDEX_ENVIRONMENT=production` and `VERIDEX_DEBUG=false`.
- [ ] Configure authenticated external SMTP relay with verified SPF/DKIM/DMARC records.
- [ ] Position PostgreSQL and Redis within private subnets without public exposure.
- [ ] Configure TLS termination and Web Application Firewall (WAF) reverse proxy.
- [ ] Establish automated PostgreSQL point-in-time recovery (PITR) backups.
- [ ] Define alerting thresholds on OpenTelemetry error traces and approval queue depths.

---

## 26. Current Implementation Status

### 26.1 Implemented & Verified Capabilities
- FastAPI backend foundation with versioned REST API (`/api/v1/*`).
- Next.js 16 SecOps web application with 14 operational views and Edge Middleware RBAC (`frontend/src/middleware.ts`).
- PostgreSQL persistence with 9 linear Alembic migrations.
- Multi-user onboarding: individual workspaces and token-rotated admin invitations.
- Five-tier canonical RBAC model (`ADMIN`, `SECURITY_ANALYST`, `AUDITOR`, `AGENT_OPERATOR`, `VIEWER`).
- Agent and Tool Registries with explicit default-deny permission mappings.
- Deterministic Policy Engine with safe AST condition tree evaluation.
- Quantitative Risk Engine with four-vector scoring (Tool 35%, Data 25%, Agent 20%, Context 20%) and 5-stage precedence.
- HITL Approval Queue for suspended high-risk executions.
- Controlled Tool Executor with 5 registered coroutine handlers across 6 slugs (`math-calculator`, `calculator`, `echo`, `system-status`, `data-lookup`, `slow-operation`).
- OpenTelemetry distributed tracing and Jaeger integration.
- Dedicated test database safety guard (`veridex_test`) and mock email provider fixtures.
- Functional administrative CLI subcommands (`dev`, `test`).

### 26.2 Incomplete, Stubbed, or Unverified Areas
- **Dynamic Security Detection:** `app.security` is an empty package stub (`__init__.py`).
- **Incident Management:** `app.incidents` is an empty package stub (`__init__.py`).
- **Cryptographic Hash Chaining:** Audit log uses `arguments_hash` but lacks a tamper-evident hash chain or Merkle tree.
- **CLI Commands:** `seed`, `verify-audit`, `simulate-attack`, `run-demo`, and `eval` are non-functional stubs.
- **Production SMTP:** Real external SMTP relay deliverability is unverified (local console provider used).
- **Production Cloud Deployment:** No live production cloud deployment has been conducted.
- **Untrusted Code Sandboxing:** Does not provide arbitrary code execution or microVM sandboxing.

---

## 27. Known Limitations and Roadmap

### 27.1 Security & Threat Detection
- Implement heuristic and pattern-based prompt-injection filters in `backend/app/security/`.
- Author incident management workflows and alert dispatching in `backend/app/incidents/`.
- Implement replay and idempotency protection on tool execution requests.

### 27.2 Cryptographic Audit Integrity
- Specify and implement a tamper-evident Merkle tree or hash-chained ledger for audit records.
- Author an independent CLI verification tool (`veridex verify-audit`) to prove log integrity.

### 27.3 Tool Execution Sandboxing
- Evaluate gVisor or containerized process sandboxing for executing arbitrary external tool scripts.
- Enforce memory, CPU, and network egress limits per tool execution.

### 27.4 CLI & Developer Experience
- Implement functional database seeding (`veridex seed`) with realistic synthetic agent, tool, and policy fixtures.
- Implement an automated demo scenario runner (`veridex run-demo`).
- Implement the evaluation framework command (`veridex eval`).

### 27.5 Documentation & Operations
- Re-baseline legacy documentation (`CHANGELOG.md`, `API_GUIDE.md`, `SECURITY.md`, `THREAT_MODEL.md`).
- Formally select and commit an authoritative repository-wide `LICENSE` file.

---

## 28. Contributing

Contributions should strictly preserve VERIDEX's zero-trust governance boundaries:

1. **Backend Authorization Authoritative:** Never rely solely on frontend route guards; all mutations must be checked by backend dependencies.
2. **Tenant Scoping Mandatory:** All queries and operations must enforce `organization_id` boundaries.
3. **Deterministic Logic:** Security decisions must be enforced in deterministic Python/TypeScript logic.
4. **Test Isolation Enforced:** Tests must execute exclusively against `veridex_test` using `MockEmailProvider`.
5. **No Secrets in Commits:** Never commit credentials, `.env` files, or local database dumps.

### Workflow
```bash
git checkout -b feat/your-feature-name

# Run quality checks before submitting
python -m ruff check app/ tests/
python -m mypy app/
python -m pytest tests/ -v
npm --prefix frontend run lint
npx --prefix frontend tsc --noEmit
```

---

## 29. License

There is currently **no formal root `LICENSE` file** in the repository. While backend package metadata in `pyproject.toml` references `MIT`, formal repository-wide licensing terms remain pending organizational determination. Until an authoritative license file is added to the root, the project's overall license should be treated as **not yet established**.

---

## 30. Disclaimer

VERIDEX is an actively developed software platform designed to establish governance controls and observability around registered AI-agent tool invocations.

The presence of a governance decision, risk score, approval queue, or audit record does not guarantee that an agent, model, tool, infrastructure component, or resulting action is free from error, exploit, or unintended behavior. The platform governs only execution paths that are explicitly routed through its control plane.

Deployment owners remain solely responsible for configuring policies, securing credentials, validating tool implementations, conducting security testing, and evaluating the real-world operational risks of their integrated agents.

---

<div align="center">

## Govern AI Actions. Enforce Policy. Preserve Accountability.

**VERIDEX — AI Agent Governance, Security, Audit & Observability**

*From tool access to accountable execution.*

</div>
