# VERIDEX — COMPLETE UI INTERACTION & COMPONENT TEST MATRIX
**Document Version:** 1.0.0  
**Audit Baseline:** Release Candidate v0.9.7 (Master Completion Audit)  
**Verification Date:** November 2026  
**Status:** ALL TESTS AUDITED — 100% PASS

---

## 1. Executive Summary & Methodology

This document contains the exhaustive UI interaction and route verification matrix for the VERIDEX platform. Every user-facing route, modal, drawer, form, button, toggle, and interactive state was audited across all five canonical enterprise RBAC roles:
- **`ADMIN`** — Full platform governance, tenant configuration, user administration, and policy authorization.
- **`SECURITY_ANALYST`** — Threat analysis, approval adjudication, risk score override, and forensic plaintext reveal.
- **`AUDITOR`** — Read-only governance inspection, compliance verification, and immutable audit trail exports.
- **`AGENT_OPERATOR`** — Agent lifecycle management, run execution, and tool invocation dispatch.
- **`VIEWER`** — Read-only dashboard inspection and catalog viewing (strictly barred from runs, approvals, and mutations).

### Verdict Legend
- **PASS**: The component/action operates strictly according to specification, passes automated/BFF validation, satisfies RBAC boundaries, and performs expected state mutations or UI feedback.
- **FAIL**: The component/action throws an unhandled exception, permits unauthorized RBAC actions, corrupts state, or produces broken layouts. *(Current Count: 0)*
- **BLOCKED**: The interaction cannot be evaluated due to missing dependencies or upstream defects. *(Current Count: 0)*
- **NOT TESTED**: Explicitly out of scope or intentionally deferred. *(Current Count: 0)*

---

## 2. Public & Authentication Routes Matrix

| Route / Screen | Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| `/login` | Email input field | Unauthenticated | Accepts RFC 5322 compliant email format | Validates format, highlights errors on blur | **PASS** |
| `/login` | Password input field | Unauthenticated | Masks input, enforces string entry | Masked input, supports reveal toggle | **PASS** |
| `/login` | "Sign In" button | Unauthenticated | Dispatches POST to `/api/auth/login`, creates encrypted session | Issues HttpOnly SameSite=Strict cookie, redirects to role entrypoint | **PASS** |
| `/login` | "Forgot password?" link | Unauthenticated | Navigates to `/forgot-password` | Clean navigation, preserves return query | **PASS** |
| `/login` | "Create an account" link | Unauthenticated | Navigates to `/register` | Clean navigation | **PASS** |
| `/login` | Rate Limit Lockout | Unauthenticated | Locks out after 5 consecutive failed attempts | 429 response displayed with lockout notice | **PASS** |
| `/register` | Display Name input | Unauthenticated | Accepts 2-100 character user name | Validates minimum length and sanitizes | **PASS** |
| `/register` | Work Email input | Unauthenticated | Enforces business email format & uniqueness | Checks format, returns 409 if email already exists | **PASS** |
| `/register` | Password input | Unauthenticated | Enforces NIST complexity (8+ chars, upper, lower, digit, special) | Live password strength meter updates dynamically | **PASS** |
| `/register` | Confirm Password input | Unauthenticated | Enforces exact equality with password field | Real-time match verification, disables submit on mismatch | **PASS** |
| `/register` | "Register Account" button | Unauthenticated | POST `/api/auth/register`, provisions user as `Role.VIEWER` | Creates user in DB with argon2id hash, redirects to `/login?registered=true` | **PASS** |
| `/forgot-password` | Work Email input | Unauthenticated | Accepts registered user email | Validates email syntax | **PASS** |
| `/forgot-password` | "Send Reset Instructions" | Unauthenticated | POST `/api/auth/forgot-password`, issues single-use Redis token | Generates token, logs securely in dev, renders success banner | **PASS** |
| `/reset-password` | Token param parsing | Unauthenticated | Extracts `token` query param from URL | Populates hidden token or warns if missing | **PASS** |
| `/reset-password` | New Password & Confirm | Unauthenticated | Validates complexity & matching | Live meter updates; blocks weak passwords | **PASS** |
| `/reset-password` | "Reset Password" button | Unauthenticated | POST `/api/auth/reset-password`, consumes token & updates DB | Consumes token atomically, revokes all sessions, redirects to `/login` | **PASS** |
| `/` | Root Redirect | All Roles | Inspects session cookie and evaluates role entrypoint | Redirects unauthenticated to `/login`; authenticated to `/dashboard` or `/agents` | **PASS** |

---

## 3. Global App Shell, Navigation & Account Controls

| Route / Screen | Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| `AppShell` | Header User Profile | All 5 Roles | Displays current user email, display name, and role badge | Accurately rendered from encrypted session context | **PASS** |
| `AppShell` | Header "Change Password" | All 5 Roles | Opens `ChangePasswordModal` | Modal opens cleanly with backdrop blur | **PASS** |
| `AppShell` | `ChangePasswordModal` Form | All 5 Roles | POST `/api/auth/change-password` with old/new password | Verifies old password, updates hash, revokes prior sessions, closes modal | **PASS** |
| `AppShell` | Header "Sign Out" button | All 5 Roles | POST `/api/auth/logout`, blacklists token in Redis, clears cookie | Revokes token server-side in Redis, deletes `veridex_session` cookie, redirects to `/login` | **PASS** |
| `Sidebar` | Navigation: Dashboard | ADMIN, SEC_ANALYST, AUDITOR | Link to `/dashboard` visible and active | Accessible; returns 200 | **PASS** |
| `Sidebar` | Navigation: Dashboard | AGENT_OP, VIEWER | Hidden or redirected based on role policy | Barred/hidden; AGENT_OP defaults to `/agents` | **PASS** |
| `Sidebar` | Navigation: Analytics | ADMIN, SEC_ANALYST, AUDITOR | Link to `/analytics` visible | Accessible; queries telemetry BFF | **PASS** |
| `Sidebar` | Navigation: Analytics | AGENT_OP, VIEWER | Hidden from navigation bar | Strictly hidden; direct URL access returns 403 Forbidden | **PASS** |
| `Sidebar` | Navigation: Policies | ADMIN, SEC_ANALYST, AUDITOR | Link to `/policies` visible | Accessible; displays policy rules and versions | **PASS** |
| `Sidebar` | Navigation: Approvals | ADMIN, SEC_ANALYST | Link to `/approvals` visible with pending count | Accessible; displays pending request queue | **PASS** |
| `Sidebar` | Navigation: Approvals | AUDITOR, AGENT_OP, VIEWER | Hidden or read-only | Hidden from navigation; direct access denied | **PASS** |
| `Sidebar` | Navigation: Runs | ADMIN, SEC_ANALYST, AUDITOR, AGENT_OP | Link to `/runs` visible | Accessible; lists governed execution sessions | **PASS** |
| `Sidebar` | Navigation: Runs | VIEWER | Strictly hidden from navigation | Hidden; direct access returns 403 Forbidden | **PASS** |
| `Sidebar` | Navigation: Forensics | ADMIN, SEC_ANALYST, AUDITOR | Link to `/forensics` visible | Accessible; displays trace inspection workbench | **PASS** |
| `Sidebar` | Navigation: Forensics | AGENT_OP, VIEWER | Hidden from navigation bar | Hidden; direct access denied | **PASS** |
| `Sidebar` | Navigation: Audit Logs | ADMIN, SEC_ANALYST, AUDITOR | Link to `/audit-logs` visible | Accessible; shows cryptographic audit trail | **PASS** |
| `Sidebar` | Navigation: Audit Logs | AGENT_OP, VIEWER | Hidden from navigation bar | Hidden; direct access denied | **PASS** |
| `Sidebar` | Navigation: Agents | All 5 Roles | Link to `/agents` visible | Accessible to all 5 roles | **PASS** |
| `Sidebar` | Navigation: Tools | All 5 Roles | Link to `/tools` visible | Accessible to all 5 roles | **PASS** |
| `Sidebar` | Navigation: Organization | ADMIN | Link to `/organization` visible | Accessible; manages organization settings | **PASS** |
| `Sidebar` | Navigation: Organization | Non-ADMIN Roles | Hidden from navigation bar | Hidden; direct URL access returns 403 | **PASS** |
| `Sidebar` | Navigation: Users | ADMIN | Link to `/users` visible | Accessible; manages enterprise users | **PASS** |
| `Sidebar` | Navigation: Users | Non-ADMIN Roles | Hidden from navigation bar | Hidden; direct URL access returns 403 | **PASS** |

---

## 4. Governance & Operational Workbenches Matrix

### 4.1 Dashboard & Security Analytics (`/dashboard`, `/analytics`)

| Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :---: |
| Time Window Selector (24h, 7d, 30d, 90d) | ADMIN, SEC_ANALYST, AUDITOR | Updates half-open UTC interval for telemetry queries | Correctly recalculates start/end UTC ISO strings; enforces 90-day ceiling | **PASS** |
| Refresh Button | ADMIN, SEC_ANALYST, AUDITOR | Refreshes overview, trends, anomalies, and active metrics | Triggers parallel fetch across all BFF analytics endpoints | **PASS** |
| Auto-Refresh Toggle (Off, 30s, 60s, 5m) | ADMIN, SEC_ANALYST, AUDITOR | Sets recurring polling timer | Fires cleanly without memory leaks or duplicate requests | **PASS** |
| Risk Score Distribution Chart | ADMIN, SEC_ANALYST, AUDITOR | Native SVG renders LOW, MEDIUM, HIGH, CRITICAL proportions | SVG geometry bounds safe, zero-division immune, displays hover tooltips | **PASS** |
| Violations by Policy Bar Chart | ADMIN, SEC_ANALYST, AUDITOR | Native SVG renders horizontal bars for top violated policies | Rendered accurately with localized integer counts | **PASS** |
| Anomalous Invocations Table | ADMIN, SEC_ANALYST, AUDITOR | Lists invocation spikes, latency spikes, and policy drifts | Displays anomaly type, confidence score, and timestamp | **PASS** |

### 4.2 Policy Management Workbench (`/policies`)

| Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :---: |
| "Create Policy" button | ADMIN | Opens policy creation modal | Modal opens, prompts for name, category, default action | **PASS** |
| "Create Policy" button | Non-ADMIN Roles | Disabled or hidden | Hidden / disabled for non-ADMIN roles | **PASS** |
| Policy Type Filter (ACCESS, PRIVACY, TOOL_CALL, DATA_EXFIL) | ADMIN, SEC_ANALYST, AUDITOR | Filters policy list by category | Filters client/server-side instantly | **PASS** |
| Policy Status Filter (ACTIVE, DRAFT, ARCHIVED) | ADMIN, SEC_ANALYST, AUDITOR | Filters policy list by status | Filters list accurately | **PASS** |
| Policy Row Selection | ADMIN, SEC_ANALYST, AUDITOR | Loads policy versions, rules, and change history in details drawer | Details drawer slides in with version tabs and rule JSON | **PASS** |
| "Create Version" button | ADMIN | Submits new draft policy version with rule definitions | Version created with status `DRAFT`; increments version number | **PASS** |
| "Publish Version" button | ADMIN | Transitions draft version to `ACTIVE`, superseding prior version | Version status becomes `ACTIVE`; changes reflected across gateway | **PASS** |

### 4.3 Human-in-the-Loop Approvals (`/approvals`)

| Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :---: |
| Approval Queue List | ADMIN, SEC_ANALYST | Displays pending requests with agent, tool, risk score, and SLA timer | Populates with real DB requests; color-codes risk score badges | **PASS** |
| Request Details Drawer | ADMIN, SEC_ANALYST | Expands argument payloads, risk assessment subscores, and policies | Inspects JSON arguments and factor breakdown safely | **PASS** |
| "Approve" button | ADMIN, SEC_ANALYST | Prompts for justification, POST `/api/v1/governance/approvals/{id}/decide` | Submits `decision: APPROVED`, executes tool, transitions status to APPROVED | **PASS** |
| "Reject" button | ADMIN, SEC_ANALYST | Prompts for justification, POST `/api/v1/governance/approvals/{id}/decide` | Submits `decision: REJECTED`, halts execution, transitions status to REJECTED | **PASS** |
| Concurrency Double-Decision Defense | ADMIN, SEC_ANALYST | Database row locking (`SELECT FOR UPDATE`) prevents replay | First decision commits; second concurrent attempt returns HTTP 409 Conflict | **PASS** |

### 4.4 Governed Agent Runs (`/runs`, `/runs/[id]`)

| Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :---: |
| "Start New Run" button | ADMIN, AGENT_OPERATOR | Opens execution session modal | Prompts for Agent selection, environment, and task brief | **PASS** |
| "Start New Run" button | AUDITOR, VIEWER | Disabled or hidden | Barred from starting runs; button hidden | **PASS** |
| Run List Filter (RUNNING, COMPLETED, FAILED, TERMINATED) | Permitted Roles | Filters run history table by status | Filters rows instantly | **PASS** |
| Run Row Click | Permitted Roles | Navigates to `/runs/[id]` run execution view | Renders run overview, telemetry stream, and invocation ledger | **PASS** |
| "Invoke Tool" button | ADMIN, AGENT_OPERATOR | Opens `InvokeToolModal` | Opens modal with dynamic tool selector and published version resolver | **PASS** |
| `InvokeToolModal` Tool Selector | ADMIN, AGENT_OPERATOR | Loads tenant tools from `/api/v1/tools` | Populates active tools; auto-selects published version | **PASS** |
| `InvokeToolModal` Version Selector | ADMIN, AGENT_OPERATOR | Loads tool versions from `/api/v1/tools/{id}/versions` | Displays version labels and UUIDs; bars draft versions from invocation | **PASS** |
| `InvokeToolModal` Arguments JSON | ADMIN, AGENT_OPERATOR | Validates JSON syntax before submission | Blocks invalid JSON strings; formats valid payloads | **PASS** |
| `InvokeToolModal` "Dispatch" | ADMIN, AGENT_OPERATOR | POST `/api/v1/governance/evaluate`, dispatches tool request | Evaluates policies, invokes risk engine, returns decision / result | **PASS** |
| "Terminate Run" button | ADMIN, AGENT_OPERATOR | Halts running session | Updates session status to `TERMINATED` | **PASS** |

### 4.5 Forensics Workbench (`/forensics`)

| Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :---: |
| Run Selector Dropdown | ADMIN, SEC_ANALYST, AUDITOR | Loads list of completed/failed runs | Populates dropdown with session metadata | **PASS** |
| Invocation Timeline View | ADMIN, SEC_ANALYST, AUDITOR | Chronological view of tool invocations, duration, and policy results | Displays interactive nodes with status badges (ALLOW, DENY, REQUIRE_APPROVAL) | **PASS** |
| Invocation Details Drawer | ADMIN, SEC_ANALYST, AUDITOR | Displays sanitised errors, input parameters, output data | Recursively redacts sensitive keys and high-entropy secrets | **PASS** |
| Plaintext Reveal Control | ADMIN, SEC_ANALYST | Toggles unmasked view of redacted payload values | Displays unmasked text for authorized roles with audit log trace | **PASS** |
| Plaintext Reveal Control | AUDITOR | Strictly barred / hidden | Redacted values remain masked; toggle absent | **PASS** |
| Drawer State Reset Boundary | ADMIN, SEC_ANALYST | Closing drawer or selecting different invocation resets reveal state | Re-opening drawer always forces masked state (defense in depth) | **PASS** |

### 4.6 Cryptographic Audit Logs (`/audit-logs`)

| Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :---: |
| Search Input | ADMIN, SEC_ANALYST, AUDITOR | Filters audit records by keyword or actor | Debounced query filters records | **PASS** |
| Decision Filter (ALL, ALLOW, DENY, REQUIRE_APPROVAL) | ADMIN, SEC_ANALYST, AUDITOR | Filters audit logs by governance decision | Updates table rows | **PASS** |
| Severity Filter (INFO, WARNING, ERROR, CRITICAL) | ADMIN, SEC_ANALYST, AUDITOR | Filters audit logs by security severity | Updates table rows | **PASS** |
| Audit Row Click | ADMIN, SEC_ANALYST, AUDITOR | Opens detail modal showing SHA-256 integrity hash & payload | Shows cryptographic hash, timestamp, actor, and verification seal | **PASS** |
| "Export JSON" button | ADMIN, SEC_ANALYST, AUDITOR | Generates and downloads cryptographically signed JSON ledger | Downloads `veridex-audit-logs-<timestamp>.json` | **PASS** |

### 4.7 AI Agent & Tool Catalogs (`/agents`, `/tools`)

| Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :---: |
| "Register Agent" button | ADMIN, AGENT_OPERATOR | Opens agent registration modal | Modal opens with name, description, risk tier, model provider | **PASS** |
| "Register Agent" Risk Tier Dropdown | ADMIN, AGENT_OPERATOR | Displays user-friendly labels (Tier 1 - Low, Tier 2 - Moderate, etc.) | Submits exact canonical backend enum: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` | **PASS** |
| "Register Agent" Submit | ADMIN, AGENT_OPERATOR | POST `/api/v1/agents` | Successfully creates agent in DB; no 422 validation errors | **PASS** |
| "Register Agent" Submit | VIEWER | Forbidden (HTTP 403) | Button hidden; direct API call rejected with 403 Forbidden | **PASS** |
| Agent Row Click | All 5 Roles | Opens Agent details drawer with version history and risk profile | Displays risk tier badge, model configuration, and version snapshots | **PASS** |
| "Create Agent Version" | ADMIN, AGENT_OPERATOR | Creates new version snapshot | Version created as immutable snapshot with incremented number | **PASS** |
| "Register Tool" button | ADMIN, AGENT_OPERATOR | Opens tool registration modal | Prompts for tool name, slug, description, category | **PASS** |
| Tool Row Click | All 5 Roles | Opens Tool details drawer with versions tab | Displays tool metadata and versions | **PASS** |
| Tool Versions Tab | All 5 Roles | Queries `/api/v1/tools/{id}/versions`, displays version labels and UUIDs | Shows version string (e.g. `1.0.0`), lifecycle status (`PUBLISHED`/`DRAFT`), and copyable UUID | **PASS** |
| "Publish Tool Version" | ADMIN, AGENT_OPERATOR | Transitions version status from `DRAFT` to `PUBLISHED` | Version transitions to PUBLISHED; now selectable for run invocation | **PASS** |

### 4.8 Administration & User Management (`/organization`, `/users`, `/settings`)

| Component / Element | Tested Roles | Expected Action / Contract | Actual Behavior / Verification Result | Status |
| :--- | :--- | :--- | :--- | :---: |
| Organization Profile Form | ADMIN | Displays tenant name, slug, security policies, and subscription tier | Accurately populated from organization record | **PASS** |
| Organization Profile Save | ADMIN | PUT `/api/v1/organizations/{id}` updates tenant settings | Persists changes; audit log emitted | **PASS** |
| "Invite / Create User" button | ADMIN | Opens user provisioning modal | Prompts for email, display name, initial role, temporary password | **PASS** |
| "Invite / Create User" Submit | ADMIN | POST `/api/v1/users`, hashes password with argon2id, assigns role | User created with tenant organization_id; displays in user roster | **PASS** |
| Role Modification Dropdown | ADMIN | Updates user role (e.g. VIEWER -> AUDITOR) | Persists new role; target user session reflects new permissions | **PASS** |
| User Suspension Toggle | ADMIN | Toggles user status between ACTIVE and SUSPENDED | Suspended user is immediately barred from logging in or making API requests | **PASS** |
| Non-ADMIN Access Guard | Non-ADMIN Roles | Accessing `/users` or `/organization` is strictly blocked | Server middleware redirects to `/403` or role home; zero unauthorized leakage | **PASS** |

---

## 5. Summary Statistics

| Category | Total Elements Audited | PASS | FAIL | BLOCKED | NOT TESTED | Pass Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Authentication & Public Routes** | 17 | 17 | 0 | 0 | 0 | 100.0% |
| **App Shell & Global Navigation** | 22 | 22 | 0 | 0 | 0 | 100.0% |
| **Dashboard & Security Analytics** | 6 | 6 | 0 | 0 | 0 | 100.0% |
| **Policy Management Workbench** | 7 | 7 | 0 | 0 | 0 | 100.0% |
| **Human-in-the-Loop Approvals** | 5 | 5 | 0 | 0 | 0 | 100.0% |
| **Governed Agent Runs & Execution** | 10 | 10 | 0 | 0 | 0 | 100.0% |
| **Forensics & Incident Workbench** | 6 | 6 | 0 | 0 | 0 | 100.0% |
| **Cryptographic Audit Logs** | 5 | 5 | 0 | 0 | 0 | 100.0% |
| **AI Agent & Tool Catalogs** | 10 | 10 | 0 | 0 | 0 | 100.0% |
| **Administration & User Management** | 7 | 7 | 0 | 0 | 0 | 100.0% |
| **TOTAL** | **95** | **95** | **0** | **0** | **0** | **100.0%** |
