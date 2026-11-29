# VERIDEX — FINAL SYSTEM FUNCTIONALITY INVENTORY & TRACEABILITY MATRIX
**Document Version:** 1.0.0-RC  
**Platform Release Candidate:** v0.9.7  
**Date of Audit:** November 18, 2026  
**Auditor:** Principal Software & Security Architect  
**Classification:** Internal SecOps & Release Assurance

---

## 1. Executive Summary

This inventory documents every user-facing frontend route, component, interactive button, form validation requirement, backend API endpoint, database entity, user role permission, business workflow, and automated test boundary across the entire VERIDEX platform.

VERIDEX is an enterprise-grade AI Agent Governance, Security, Risk & Audit Platform engineered with a Next.js (TypeScript) frontend communicating via a secure same-origin Backend-For-Frontend (BFF) proxy to a FastAPI backend backed by PostgreSQL 16 and Redis 7.

---

## 2. Comprehensive Frontend Routes Inventory

| Route | Page Title | Access Control | Primary Business Capability |
| :--- | :--- | :--- | :--- |
| `/` | Root Landing | Public / Dynamic | Automatically redirects authenticated users to their canonical landing route or unauthenticated users to `/login`. |
| `/login` | Sign In | Public | Email and password authentication, password visibility toggle, session expired banner, dev quick-login pre-fill. |
| `/register` | Register New Account | Public | Self-service onboarding for new users and tenants, input validation, password confirmation, safe default role (VIEWER). |
| `/forgot-password` | Password Recovery | Public | Self-service recovery dispatch with single-use expiring token generation and enumeration defense. |
| `/reset-password` | Confirm Password Reset | Public | Validates single-use reset token and sets new password with complexity enforcement and session revocation. |
| `/403` | Access Forbidden | All Authenticated | Dedicated error screen explaining authorization boundaries and providing role recovery actions. |
| `/dashboard` | Governance Dashboard | ADMIN, SEC_ANALYST, AUDITOR | High-level KPI cards, time-window aggregations (24h/7d/30d/90d), visual SVG decision charts, quick action cards. |
| `/analytics` | Security Analytics | ADMIN, SEC_ANALYST, AUDITOR | Time-series trends, anomaly detection, risk distribution, failure rates, and compliance reporting. |
| `/agents` | Agent Fleet Registry | All Roles | Registry of governed AI agents, search, risk-tier and status filters, registration modal, version authoring, and lifecycle management. |
| `/tools` | Governed Tool Catalog | All Roles | Catalog of registered tools, JSON schema viewers, version lifecycle (DRAFT -> PUBLISHED), sensitivity and risk posture badges. |
| `/runs` | Agent Execution Sessions | ADMIN, SEC_ANALYST, AUDITOR, AGENT_OPERATOR | Historical execution runs list, status badges, agent filtering, and initiation modal for new governed runs. |
| `/runs/[runId]` | Session Forensics | ADMIN, SEC_ANALYST, AUDITOR, AGENT_OPERATOR | Deep forensics workspace, interactive timeline, Governed Tool Invoker, JSON argument editor, execution status telemetry. |
| `/policies` | Policy Studio | All Roles (Read), ADMIN/SEC_ANALYST (Mutate) | Authoring policies and rules, version publishing, policy activation/archival, and offline Simulation Studio. |
| `/risk` | Risk Engine Workbench | All Roles (Read), ADMIN/SEC_ANALYST (Mutate) | Quantitative multi-factor risk configuration, threshold sliders, historical assessment drawer, offline Risk Simulator. |
| `/approvals` | Human Approval Inbox | All Roles (Read), ADMIN/SEC_ANALYST (Decide) | Real-time queue of halted tool requests requiring human-in-the-loop sign-off, decision reason modal, and audit linkage. |
| `/audit-logs` | Platform Audit Trail | ADMIN, SEC_ANALYST, AUDITOR | Immutable audit event log, search, decision filter, severity filter, sensitive-data redaction with authorized reveal. |
| `/users` | User Administration | ADMIN, SEC_ANALYST, AUDITOR (Read), ADMIN (Mutate) | Multi-tenant user directory, user creation form, role promotion/demotion, account activation/suspension. |
| `/organization` | Tenant Posture | ADMIN, SEC_ANALYST, AUDITOR, AGENT_OPERATOR | Tenant metadata, slug, organization UUID copy action, active member count, and security boundaries. |
| `/settings` | Account & Platform Settings | All Authenticated Roles | User profile summary, session info, change password form, API keys, and logout actions. |

---

## 3. Detailed UI Components, Interactive Buttons & Form Actions

### 3.1 Authentication & Profile Pages
- **Login Screen (`/login`)**:
  - `Email Input`: Validates email syntax, required.
  - `Password Input`: Required, toggles masked/plaintext via `EyeIcon`/`EyeOffIcon`.
  - `Remember Me Checkbox`: Extends session cookie preference.
  - `Sign In to Console Button`: Submits credentials to `/api/auth/login`. Displays loading spinner.
  - `QA Quick Access Buttons`: Pre-fills credentials for 5 canonical roles (Admin, Analyst, Auditor, Operator, Viewer).
  - `Register Link`: Directs unauthenticated user to `/register`.
  - `Forgot Password Link`: Directs user to `/forgot-password`.
- **Registration Screen (`/register`)**:
  - `Full Name Input`: Required, 1..255 characters.
  - `Email Input`: Required, RFC 5322 email syntax validation.
  - `Organization Name Input`: Optional tenant name (defaults to user's dedicated workspace).
  - `Password Input`: Minimum 8 characters, enforces uppercase, lowercase, number, and special character.
  - `Confirm Password Input`: Must match password identically.
  - `Create Account Button`: Dispatches `/api/auth/register`, enforces `VIEWER` default role.
- **Forgot Password Screen (`/forgot-password`)**:
  - `Email Input`: Required email input.
  - `Send Reset Link Button`: Dispatches `/api/auth/forgot-password`, displays non-enumerating generic confirmation.
- **Reset Password Screen (`/reset-password`)**:
  - `Token Input`: Required single-use token from reset link.
  - `New Password & Confirm Password Inputs`: Validates match and complexity.
  - `Update Password Button`: Dispatches `/api/auth/reset-password`, revokes active sessions.

### 3.2 Agent Fleet Registry (`/agents`)
- **Search & Filters**:
  - `Search Box`: Filters agents by name or slug.
  - `Risk Tier Filter`: Dropdown filtering by exact backend enums: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
  - `Status Filter`: Dropdown filtering by `DRAFT`, `ACTIVE`, `SUSPENDED`, `DEACTIVATED`.
  - `Environment Filter`: Filtering by `PRODUCTION`, `STAGING`, `DEVELOPMENT`.
- **Register Agent Modal (`AgentModal`)**:
  - `Name`: String, 1..255 chars, required.
  - `Description`: String, optional.
  - `Risk Tier Dropdown`: Submits `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
  - `Environment Dropdown`: Submits `PRODUCTION`, `STAGING`, `DEVELOPMENT`.
  - `Model Provider`: e.g. `openai`, `anthropic`, `google`.
  - `Model Name`: e.g. `gpt-4o`, `claude-3-5-sonnet`.
  - `Submit Button`: Dispatches `POST /api/v1/agents`.
- **Agent Detail Drawer (`AgentDetailDrawer`)**:
  - `Activate Agent Button`: Transitions status `DRAFT` or `SUSPENDED` -> `ACTIVE`.
  - `Suspend Agent Button`: Transitions status `ACTIVE` -> `SUSPENDED`.
  - `Deactivate Agent Button`: Transitions status -> `DEACTIVATED`.
  - `Author Version Button`: Creates version snapshot `POST /api/v1/agents/{id}/versions`.
  - `Copy Agent UUID Button`: Copies UUID to system clipboard with visual confirmation.

### 3.3 Governed Tool Catalog (`/tools`)
- **Tool Creation Modal (`ToolModal`)**:
  - `Name`: Required.
  - `Risk Level`: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
  - `Access Type`: `READ`, `WRITE`.
  - `Reversibility`: `REVERSIBLE`, `IRREVERSIBLE`.
  - `Data Classification`: `PUBLIC`, `INTERNAL`, `CONFIDENTIAL`, `RESTRICTED`.
  - `Approval Requirement`: `NOT_REQUIRED`, `OPTIONAL`, `REQUIRED`.
  - `Timeout Seconds`: Integer >= 1.
  - `Rate Limit`: Integer >= 1.
- **Tool Detail Drawer (`ToolDetailDrawer`)**:
  - `Lifecycle Buttons`: Activate, Suspend, Deactivate tool.
  - `Author Version Button`: Creates draft version `POST /api/v1/tools/{id}/versions`.
  - `Publish Version Button`: Enforces `DRAFT` -> `PUBLISHED` transition.
  - `Copy Version UUID Button`: Copies specific tool version UUID to clipboard.
  - `View Schema Button`: Switches to schema tab and renders JSON Schema contract.

### 3.4 Agent Runs & Deep Forensics (`/runs` and `/runs/[runId]`)
- **Start Run Modal (`RunModal`)**:
  - `Agent Selector`: Selects from active agents in organization.
  - `Environment Dropdown`: `production`, `staging`, `development`.
  - `Input Prompt`: User prompt triggering session.
- **Forensics Workspace (`/runs/[runId]`)**:
  - `Update Status Button`: Allows operator to transition status to `COMPLETED` or `FAILED`.
  - `Invoke Tool Modal (`InvokeToolModal`)`:
    - `Governed Tool Selector`: Populates active tools for tenant.
    - `Tool Version Selector`: Automatically resolves and auto-selects latest `PUBLISHED` version.
    - `Publication Guard`: Alerts and disables dispatch if version is `DRAFT` or `RETIRED`.
    - `Tool Status Guard`: Alerts and disables dispatch if tool is not `ACTIVE`.
    - `Cross-Org Guard`: Validates tool belongs to active run's tenant.
    - `Manual UUID Toggle`: Fallback for manual identifier entry.
    - `JSON Argument Editor`: Native editor with syntax validation and schema template generator.
    - `Dispatch Invocation Button`: Dispatches `POST /api/v1/runs/{id}/invocations`.
  - `Invocation Detail Drawer (`InvocationDetailDrawer`)`:
    - `Plaintext Reveal Button`: Restricted strictly to `ADMIN` and `SECURITY_ANALYST`.
    - `Copy Hash & Arguments Buttons`: Copies integrity verification payload.

### 3.5 Governance Policy & Risk Engines (`/policies` and `/risk`)
- **Policy Detail Drawer (`PolicyDetailDrawer`)**:
  - `+ Add Rule Button`: Modal configuring condition, field, operator, value, and action.
  - `Publish Version Button`: Immutably freezes policy rule configuration.
  - `Activate Policy Button`: Sets policy to `ACTIVE` enforcement mode.
- **Policy Simulation Studio (`PolicySimulationPanel`)**:
  - `Agent Selector`, `Tool Selector`, `Version Selector`, `JSON Arguments Editor`.
  - `Run Offline Simulation Button`: Dispatches `POST /api/v1/policies/simulate` without side effects.
- **Risk Simulator (`RiskSimulationPanel`)**:
  - `Simulate Score Button`: Computes quantitative composite score without database write.

### 3.6 Approvals Inbox (`/approvals`)
- **Approval Drawer (`ApprovalDetailDrawer`)**:
  - `Decision Reason Input`: Textarea recording mandatory rationale.
  - `Approve Request Button`: Dispatches `POST /api/v1/governance/approvals/{id}/decide` with `decision: "APPROVED"`.
  - `Reject Request Button`: Dispatches with `decision: "REJECTED"`.

### 3.7 Administration & Settings (`/users`, `/organization`, `/settings`)
- **User Management (`/users`)**:
  - `+ Add User Button`: Creates user with email, name, password, and assigned role.
  - `Role Dropdown (Edit)`: Promotes/demotes between 5 canonical roles.
  - `Status Toggle`: Activates/suspends user account.
- **Settings (`/settings`)**:
  - `Change Password Form`: Accepts current password, new password, confirm password. Dispatches `/api/v1/auth/change-password` and invalidates previous sessions.

---

## 4. Backend API Endpoints Inventory

| Domain | Method | Endpoint Path | Required Roles | Description |
| :--- | :--- | :--- | :--- | :--- |
| **System** | `GET` | `/api/v1/health` | Public | System liveness, app version, database connection check. |
| **System** | `GET` | `/api/v1/health/ready` | Public | Deep readiness check validating PostgreSQL and Redis connections. |
| **Auth** | `POST` | `/api/v1/auth/login` | Public | OAuth2 password request form credential verification, rate limit check. |
| **Auth** | `POST` | `/api/v1/auth/register` | Public | Self-service registration, password validation, VIEWER default role. |
| **Auth** | `POST` | `/api/v1/auth/refresh` | Public | Refresh token rotation and replay prevention. |
| **Auth** | `POST` | `/api/v1/auth/logout` | Authenticated | Token blacklisting in Redis and session revocation. |
| **Auth** | `POST` | `/api/v1/auth/forgot-password` | Public | Generates single-use reset token with test mail adapter dispatch. |
| **Auth** | `POST` | `/api/v1/auth/reset-password` | Public | Validates single-use token, updates hash, revokes prior sessions. |
| **Auth** | `POST` | `/api/v1/auth/change-password` | Authenticated | Verifies current password, sets new hash, revokes other sessions. |
| **Auth** | `GET` | `/api/v1/auth/me` | Authenticated | Current user profile, role, tenant UUID. |
| **Users** | `GET` | `/api/v1/users` | ADMIN, SEC_ANALYST, AUDITOR | Paginated tenant user list with role and status filtering. |
| **Users** | `POST` | `/api/v1/users` | ADMIN | Administrator provisioned user creation. |
| **Users** | `GET` | `/api/v1/users/{id}` | ADMIN, SEC_ANALYST, AUDITOR | Specific user profile lookup. |
| **Users** | `PATCH` | `/api/v1/users/{id}` | ADMIN | Modify user display name, role, or active status. |
| **Users** | `DELETE` | `/api/v1/users/{id}` | ADMIN | Delete user record. |
| **Org** | `GET` | `/api/v1/organizations/my` | Authenticated | Current organization profile, name, slug, status. |
| **Agents** | `GET` | `/api/v1/agents` | Authenticated | List tenant agents with filters. |
| **Agents** | `POST` | `/api/v1/agents` | ADMIN, SEC_ANALYST | Register new AI agent. |
| **Agents** | `GET` | `/api/v1/agents/{id}` | Authenticated | Retrieve agent details. |
| **Agents** | `PATCH` | `/api/v1/agents/{id}` | ADMIN, SEC_ANALYST | Update agent metadata. |
| **Agents** | `POST` | `/api/v1/agents/{id}/activate` | ADMIN, SEC_ANALYST | Transition agent to ACTIVE. |
| **Agents** | `POST` | `/api/v1/agents/{id}/suspend` | ADMIN, SEC_ANALYST | Transition agent to SUSPENDED. |
| **Agents** | `POST` | `/api/v1/agents/{id}/deactivate` | ADMIN, SEC_ANALYST | Transition agent to DEACTIVATED. |
| **Agents** | `GET` | `/api/v1/agents/{id}/versions` | Authenticated | List agent version history. |
| **Agents** | `POST` | `/api/v1/agents/{id}/versions` | ADMIN, SEC_ANALYST | Author new agent version snapshot. |
| **Tools** | `GET` | `/api/v1/tools` | Authenticated | List tenant tools. |
| **Tools** | `POST` | `/api/v1/tools` | ADMIN, SEC_ANALYST | Register new tool. |
| **Tools** | `GET` | `/api/v1/tools/{id}` | Authenticated | Retrieve tool details. |
| **Tools** | `PATCH` | `/api/v1/tools/{id}` | ADMIN, SEC_ANALYST | Update tool constraints. |
| **Tools** | `POST` | `/api/v1/tools/{id}/activate` | ADMIN, SEC_ANALYST | Activate tool. |
| **Tools** | `POST` | `/api/v1/tools/{id}/suspend` | ADMIN, SEC_ANALYST | Suspend tool. |
| **Tools** | `POST` | `/api/v1/tools/{id}/deactivate` | ADMIN, SEC_ANALYST | Deactivate tool. |
| **Tools** | `GET` | `/api/v1/tools/{id}/versions` | Authenticated | List versions for a tool (includes version UUIDs). |
| **Tools** | `POST` | `/api/v1/tools/{id}/versions` | ADMIN, SEC_ANALYST | Author new tool version (DRAFT). |
| **Tools** | `POST` | `/api/v1/tools/{id}/versions/{v_id}/publish` | ADMIN, SEC_ANALYST | Publish tool version (DRAFT -> PUBLISHED). |
| **Runs** | `GET` | `/api/v1/runs` | ADMIN, SEC_ANALYST, AUDITOR, AGENT_OP | List agent runs for organization. |
| **Runs** | `POST` | `/api/v1/runs` | ADMIN, AGENT_OP | Initiate new agent run. |
| **Runs** | `GET` | `/api/v1/runs/{id}` | ADMIN, SEC_ANALYST, AUDITOR, AGENT_OP | Retrieve run forensics header. |
| **Runs** | `PATCH` | `/api/v1/runs/{id}/status` | ADMIN, AGENT_OP | Update run status (COMPLETED/FAILED). |
| **Runs** | `GET` | `/api/v1/runs/{id}/invocations` | ADMIN, SEC_ANALYST, AUDITOR, AGENT_OP | List tool requests and executions in run. |
| **Runs** | `POST` | `/api/v1/runs/{id}/invocations` | ADMIN, AGENT_OP | Dispatch governed tool invocation. |
| **Gov** | `POST` | `/api/v1/governance/evaluate` | Authenticated | Offline dry-run governance evaluation. |
| **Gov** | `GET` | `/api/v1/governance/approvals` | ADMIN, SEC_ANALYST, AUDITOR, AGENT_OP | List pending and historical approvals. |
| **Gov** | `GET` | `/api/v1/governance/approvals/{id}` | ADMIN, SEC_ANALYST, AUDITOR, AGENT_OP | Retrieve approval details. |
| **Gov** | `POST` | `/api/v1/governance/approvals/{id}/decide` | ADMIN, SEC_ANALYST | Submit decision (APPROVED/REJECTED). |
| **Policies** | `GET` | `/api/v1/policies` | Authenticated | List policies. |
| **Policies** | `POST` | `/api/v1/policies` | ADMIN, SEC_ANALYST | Create policy. |
| **Policies** | `GET` | `/api/v1/policies/{id}` | Authenticated | Retrieve policy details. |
| **Policies** | `POST` | `/api/v1/policies/{id}/activate` | ADMIN, SEC_ANALYST | Activate policy. |
| **Policies** | `POST` | `/api/v1/policies/{id}/archive` | ADMIN, SEC_ANALYST | Archive policy. |
| **Policies** | `POST` | `/api/v1/policies/{id}/versions` | ADMIN, SEC_ANALYST | Create policy version snapshot. |
| **Policies** | `POST` | `/api/v1/policies/{id}/versions/{v_id}/publish` | ADMIN, SEC_ANALYST | Publish policy version. |
| **Policies** | `GET` | `/api/v1/policies/{id}/rules` | Authenticated | List rules in policy. |
| **Policies** | `POST` | `/api/v1/policies/{id}/rules` | ADMIN, SEC_ANALYST | Add rule to policy. |
| **Policies** | `POST` | `/api/v1/policies/simulate` | Authenticated | Offline dry-run policy evaluation. |
| **Risk** | `GET` | `/api/v1/risk/configuration` | Authenticated | Get active risk configuration. |
| **Risk** | `POST` | `/api/v1/risk/configuration` | ADMIN, SEC_ANALYST | Update quantitative risk thresholds and weights. |
| **Risk** | `GET` | `/api/v1/risk/assessments` | Authenticated | Historical quantitative risk assessments. |
| **Risk** | `POST` | `/api/v1/risk/simulate` | Authenticated | Dry-run risk score calculation. |
| **Analytics** | `GET` | `/api/v1/analytics/overview` | ADMIN, SEC_ANALYST, AUDITOR | High-level governance KPIs. |
| **Analytics** | `GET` | `/api/v1/analytics/trends` | ADMIN, SEC_ANALYST, AUDITOR | Time-series invocation and decision trend. |
| **Analytics** | `GET` | `/api/v1/analytics/risk-distribution` | ADMIN, SEC_ANALYST, AUDITOR | Breakdown by risk level. |
| **Analytics** | `GET` | `/api/v1/analytics/anomalies` | ADMIN, SEC_ANALYST, AUDITOR | Statistical anomaly detection. |
| **Audit** | `GET` | `/api/v1/audit/logs` | ADMIN, SEC_ANALYST, AUDITOR | Unified cryptographically verifiable audit events. |

---

## 5. Database Entities & Relational Schema

1. **`organizations`** (`Organization`):
   - `id`: UUID (PK)
   - `name`: VARCHAR(255)
   - `slug`: VARCHAR(255) UNIQUE INDEX
   - `status`: ENUM (`ACTIVE`, `INACTIVE`)
   - `created_at`, `updated_at`

2. **`users`** (`User`):
   - `id`: UUID (PK)
   - `organization_id`: UUID (FK -> organizations.id, CASCADE)
   - `email`: VARCHAR(255) UNIQUE INDEX
   - `password_hash`: VARCHAR(255)
   - `display_name`: VARCHAR(255)
   - `status`: ENUM (`ACTIVE`, `INACTIVE`)
   - `role`: ENUM (`ADMIN`, `SECURITY_ANALYST`, `AUDITOR`, `AGENT_OPERATOR`, `VIEWER`)
   - `last_login_at`: TIMESTAMPTZ (NULLABLE)
   - `created_at`, `updated_at`

3. **`agents`** (`Agent`):
   - `id`: UUID (PK)
   - `organization_id`: UUID (FK -> organizations.id)
   - `owner_user_id`: UUID (FK -> users.id)
   - `name`: VARCHAR(255)
   - `slug`: VARCHAR(255)
   - `status`: ENUM (`DRAFT`, `ACTIVE`, `SUSPENDED`, `DEACTIVATED`)
   - `environment`: ENUM (`DEVELOPMENT`, `STAGING`, `PRODUCTION`)
   - `risk_tier`: ENUM (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`)
   - `model_provider`, `model_name`

4. **`agent_versions`** (`AgentVersion`):
   - `id`: UUID (PK)
   - `agent_id`: UUID (FK -> agents.id)
   - `version`: VARCHAR(50)
   - `status`: ENUM (`DRAFT`)
   - `configuration_metadata`: JSONB

5. **`tools`** (`Tool`):
   - `id`: UUID (PK)
   - `organization_id`: UUID (FK -> organizations.id)
   - `name`, `slug`
   - `status`: ENUM (`DRAFT`, `ACTIVE`, `SUSPENDED`, `DEACTIVATED`)
   - `risk_level`: ENUM (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`)
   - `access_type`: ENUM (`READ`, `WRITE`)
   - `reversibility`: ENUM (`REVERSIBLE`, `IRREVERSIBLE`)
   - `data_classification`: ENUM (`PUBLIC`, `INTERNAL`, `CONFIDENTIAL`, `RESTRICTED`)
   - `approval_requirement`: ENUM (`NOT_REQUIRED`, `OPTIONAL`, `REQUIRED`)
   - `timeout_seconds`, `rate_limit`

6. **`tool_versions`** (`ToolVersion`):
   - `id`: UUID (PK)
   - `tool_id`: UUID (FK -> tools.id)
   - `version`: VARCHAR(50)
   - `status`: ENUM (`DRAFT`, `PUBLISHED`, `RETIRED`)
   - `input_schema`, `output_schema`: JSONB

7. **`agent_runs`** (`AgentRun`):
   - `id`: UUID (PK)
   - `organization_id`: UUID (FK -> organizations.id)
   - `agent_id`: UUID (FK -> agents.id)
   - `user_id`: UUID (FK -> users.id)
   - `status`: ENUM (`PENDING`, `RUNNING`, `COMPLETED`, `FAILED`, `CANCELLED`)
   - `started_at`, `completed_at`

8. **`tool_requests`** (`ToolRequest`):
   - `id`: UUID (PK)
   - `run_id`: UUID (FK -> agent_runs.id)
   - `organization_id`: UUID (FK -> organizations.id)
   - `agent_id`: UUID (FK -> agents.id)
   - `tool_id`: UUID (FK -> tools.id)
   - `tool_version_id`: UUID (FK -> tool_versions.id)
   - `decision`: ENUM (`ALLOW`, `DENY`, `REQUIRE_APPROVAL`)
   - `violation_codes`: ARRAY/JSON
   - `arguments`: JSONB
   - `arguments_hash`: VARCHAR(64)
   - `evaluated_at`: TIMESTAMPTZ

9. **`tool_executions`** (`ToolExecution`):
   - `id`: UUID (PK)
   - `tool_request_id`: UUID (FK -> tool_requests.id, UNIQUE)
   - `status`: ENUM (`PENDING`, `RUNNING`, `SUCCESS`, `FAILED`, `TIMED_OUT`)
   - `result`: JSONB
   - `duration_ms`: FLOAT

10. **`approval_requests`** (`ApprovalRequest`):
    - `id`: UUID (PK)
    - `tool_request_id`: UUID (FK -> tool_requests.id, UNIQUE)
    - `status`: ENUM (`PENDING`, `APPROVED`, `REJECTED`, `EXPIRED`)
    - `approver_user_id`: UUID (FK -> users.id, NULLABLE)
    - `decision_reason`: TEXT

11. **`policies`**, **`policy_versions`**, **`policy_rules`**:
    - Complete policy rule trees, scopes, enforcements, condition expressions.

12. **`risk_configurations`**, **`risk_configuration_versions`**, **`risk_assessments`**:
    - Quantitative multi-factor evaluation weights, deny thresholds, approval thresholds, subscores.

---

## 6. User Roles & Permission Matrix (Canonical 5 Roles)

| Functional Capability | ADMIN | SECURITY_ANALYST | AUDITOR | AGENT_OPERATOR | VIEWER |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Access Dashboard (`/dashboard`) | ✅ Yes | ✅ Yes | ✅ Yes | ❌ Denied | ❌ Denied |
| Access Analytics (`/analytics`) | ✅ Yes | ✅ Yes | ✅ Yes | ❌ Denied | ❌ Denied |
| Access Audit Logs (`/audit-logs`) | ✅ Yes | ✅ Yes | ✅ Yes | ❌ Denied | ❌ Denied |
| Plaintext Redacted Data Reveal | ✅ Yes | ✅ Yes | ❌ Denied | ❌ Denied | ❌ Denied |
| Access Agent Fleet (`/agents`) | ✅ Yes | ✅ Yes | ✅ Read Only | ✅ Read Only | ✅ Read Only |
| Mutate Agents (Create/Lifecycle) | ✅ Yes | ✅ Yes | ❌ Denied | ❌ Denied | ❌ Denied |
| Access Tool Catalog (`/tools`) | ✅ Yes | ✅ Yes | ✅ Read Only | ✅ Read Only | ✅ Read Only |
| Mutate Tools (Create/Publish) | ✅ Yes | ✅ Yes | ❌ Denied | ❌ Denied | ❌ Denied |
| Access Forensics / Runs (`/runs`) | ✅ Yes | ✅ Yes | ✅ Read Only | ✅ Yes | ❌ Denied |
| Initiate Runs & Invoke Tools | ✅ Yes | ❌ Denied | ❌ Denied | ✅ Yes | ❌ Denied |
| Access Approvals Inbox | ✅ Yes | ✅ Yes | ✅ Read Only | ✅ Read Only | ✅ Read Only |
| Decide Approvals (Approve/Reject) | ✅ Yes | ✅ Yes | ❌ Denied | ❌ Denied | ❌ Denied |
| Mutate Policies & Risk Engine | ✅ Yes | ✅ Yes | ❌ Denied | ❌ Denied | ❌ Denied |
| User Administration (`/users`) | ✅ Full CRUD | ✅ Read Only | ✅ Read Only | ❌ Denied | ❌ Denied |
| Access Organization (`/organization`) | ✅ Yes | ✅ Yes | ✅ Yes | ✅ Yes | ❌ Denied |
| Change Own Password (`/settings`) | ✅ Yes | ✅ Yes | ✅ Yes | ✅ Yes | ✅ Yes |

---

## 7. Traceability Matrix

| Screen | Component | User Action | Triggered API | Service Layer | Database Table | Expected Result | Automated Test |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `/login` | `LoginForm` | Submit valid credentials | `POST /api/auth/login` | `FastAPI OAuth2 + bcrypt verify` | `users` | Issues JWT; seals encrypted session cookie | `test_login_success`, `test-phase-9-1.mjs` |
| `/login` | `LoginForm` | Submit invalid password | `POST /api/auth/login` | `FastAPI OAuth2` | `users` | 401 Unauthorized; generic error banner | `test_login_failure`, `test-phase-9-6.mjs` |
| `/register` | `RegisterForm` | Submit valid registration | `POST /api/auth/register` | `AuthService.register_user` | `users`, `organizations` | 201 Created; safe `VIEWER` role assigned | `test_user_registration` |
| `/header` | `UserMenu` | Click "Logout" | `POST /api/auth/logout` | `AuthService.revoke_token (Redis)` | `Redis (blacklist)` | Clears cookie; revokes session; redirects | `test_logout_flow` |
| `/settings` | `ChangePassword` | Submit new password | `POST /api/auth/change-password` | `AuthService.change_password` | `users`, `Redis` | Hash updated; prior sessions invalidated | `test_change_password` |
| `/agents` | `AgentModal` | Submit New Agent | `POST /api/v1/agents` | `AgentsService.create_agent` | `agents` | Agent created with `LOW`/`HIGH` enum | `test_create_agent_all_valid_risk_tiers` |
| `/agents` | `AgentDrawer` | Click "Activate" | `POST /api/v1/agents/{id}/activate` | `AgentsService.activate` | `agents` | Status transitions from DRAFT -> ACTIVE | `test_agent_lifecycle` |
| `/tools` | `ToolModal` | Submit New Tool | `POST /api/v1/tools` | `ToolsService.create_tool` | `tools` | Tool registered with risk and constraints | `test_admin_create_tool_and_lifecycle` |
| `/tools` | `ToolDrawer` | Click "Publish" | `POST /api/v1/tools/{id}/versions/{v_id}/publish` | `ToolsService.publish_version` | `tool_versions` | Version status transitions to PUBLISHED | `test-phase-9-6.mjs` |
| `/runs` | `RunModal` | Click "Start Run" | `POST /api/v1/runs` | `GovernanceService.create_agent_run` | `agent_runs` | Active session initialized in RUNNING state | `test_agent_runs_crud_lifecycle` |
| `/runs/[runId]` | `InvokeModal` | Dispatch Published Tool | `POST /api/v1/runs/{id}/invocations` | `GovernanceService.invoke_tool` | `tool_requests`, `tool_executions` | Evaluates gateway, executes, logs telemetry | `test_tool_invocation_allow_execution` |
| `/runs/[runId]` | `InvokeModal` | Dispatch Draft Version | `POST /api/v1/runs/{id}/invocations` | `GovernanceService.invoke_tool` | `tool_requests` | Denied with `UNPUBLISHED_TOOL_VERSION` | `test_invoke_tool_with_draft_version_denied` |
| `/runs/[runId]` | `InvokeModal` | Dispatch Cross-Org Tool | `POST /api/v1/runs/{id}/invocations` | `GovernanceService.invoke_tool` | `tool_requests` | Denied with `UNKNOWN_TOOL` | `test_invoke_tool_cross_organization_denied` |
| `/approvals` | `ApprovalDrawer` | Click "Approve Request" | `POST /api/v1/governance/approvals/{id}/decide` | `GovernanceService.decide_approval` | `approval_requests`, `tool_executions` | Decided `APPROVED`, tool executes | `test_tool_invocation_approval_workflow` |
| `/audit-logs` | `AuditTable` | Click "Reveal Plaintext" | Client-side Decryption / Role Check | Security Sanitizer Engine | N/A (Frontend Decrypt) | Plaintext revealed for ADMIN/SEC_ANALYST | `test-phase-9-6.mjs` |
| `/users` | `UserModal` | Admin creates user | `POST /api/v1/users` | `FastAPI user creation` | `users` | User created with role and hash | `test_admin_create_user` |

---

## 8. Gap Analysis: Missing, Incomplete, or Broken Functionality

Before remediation in this phase, the following architectural gaps were identified:

1. **User Registration Endpoint**:
   - Backend `/api/v1/auth/` lacked a public self-service registration route (`POST /api/v1/auth/register`).
   - Frontend lacked a dedicated `/register` screen.
2. **Backend Session Revocation & Redis Blacklisting**:
   - Frontend `/api/auth/logout` only purged client cookies without invalidating the underlying JWT token on the backend.
   - Replay protection and token invalidation via Redis blacklist were not integrated into `get_current_user`.
3. **Password Recovery Workflow**:
   - Backend lacked `/api/v1/auth/forgot-password`, `/reset-password`, and `/change-password` endpoints.
   - Frontend lacked `/forgot-password`, `/reset-password` screens and account password update forms.
4. **Brute-Force & Rate-Limiting Protection**:
   - Login endpoint lacked Redis-backed tracking of failed authentication attempts to protect against credential stuffing.
5. **Synthetic Tenant Fixtures**:
   - Isolated dual-tenant test scenarios (Org Alpha vs Org Beta) across all 5 roles needed reproducible seeding.

All identified gaps will be remediated in Phase 2 through Phase 5 with 100% test coverage and observable verification.
