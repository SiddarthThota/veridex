# VERIDEX — Authentication, RBAC & Organization Onboarding Architecture Discovery

**Document Version:** 1.0.0  
**Date:** 2026-11-29  
**Auditor:** Senior Full-Stack Security & Governance Architect  
**Classification:** Authoritative Technical Discovery & Architecture Assessment  
**Mode:** READ-ONLY AUDIT (Zero code, schema, test, or migration changes)  

---

## 1. Executive Summary

A comprehensive architectural and implementation audit of the VERIDEX codebase was conducted to evaluate the platform's authentication, role-based access control (RBAC), multi-tenant isolation, user onboarding, and invitation workflows.

### Key Audit Findings

1. **Production-Grade Authentication Core (EXISTING):**  
   The backend implements an enterprise-grade authentication system using Python `jose` JWTs, PBKDF2/bcrypt password hashing, Redis-backed access token revocation, refresh token rotation with replay detection, and login rate limiting. All core authentication flows are operational and verified by 26 automated integration tests.

2. **Five-Role RBAC Model (EXISTING & ENFORCED):**  
   The platform implements five canonical roles: `ADMIN`, `SECURITY_ANALYST`, `AUDITOR`, `AGENT_OPERATOR`, and `VIEWER`. Route authorization is strictly enforced at the FastAPI boundary via `RequireRole` dependencies, at Next.js Edge Middleware via `decryptSession()`, and inside the BFF proxy router.

3. **Strict Single-Tenant User Model (EXISTING):**  
   The database schema enforces a strict 1:1 relationship between `User` and `Organization` via a foreign key `users.organization_id` referencing `organizations.id` with `ondelete="CASCADE"`. Every governance entity (`Agent`, `Tool`, `Policy`, `RiskAssessment`, `ToolRequest`, `AgentRun`) is strictly partitioned by `organization_id`.

4. **Invitation Workflow Partially Implemented (PARTIAL & INCONSISTENT):**  
   An invitation endpoint exists (`POST /api/v1/users/invite`) and frontend UI exists in `/users`, but invitations are stored **exclusively in Redis** with a 7-day TTL. There is **no database table** for invitations, no endpoint to list pending invitations (`GET /users/invitations`), no cancellation endpoint (`DELETE /users/invitations/{id}`), no resend endpoint, and invitations for already-registered email addresses are blocked with `409 Conflict`.

5. **Individual Mode Registration Gap (RISK & INCONSISTENT):**  
   During public registration (`POST /api/v1/auth/register`), if a user provides an `organization_name` to create their own workspace, the organization is created, but the user is **always assigned `Role.VIEWER`**. Consequently, a sole creator is permanently locked out of administering their own organization (cannot create agents, tools, policies, or invite users). Furthermore, if `organization_name` is omitted, the user is silently attached to the first active organization in the database (`select(Organization).limit(1)`), breaching tenant isolation expectations.

6. **Development QA Accounts & Quick Access Gating (RISK):**  
   The frontend login page (`/login`) statically renders "QA Quick Access" buttons that prefill credentials for all 5 canonical QA accounts (`admin@veridex.internal`, etc.). These buttons are currently rendered without environment gating (`process.env.NODE_ENV !== "production"`), posing a severe exposure risk if deployed to production.

---

## 2. Current Authentication Architecture

### 2.1 Backend Authentication Infrastructure

| Component | Implementation File | Key Class / Method | Description |
|---|---|---|---|
| **Auth Router** | [`backend/app/api/v1/auth.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/api/v1/auth.py) | `router = APIRouter(prefix="/auth")` | Handles `/register`, `/login`, `/logout`, `/refresh`, `/me`, `/verify-email`, `/resend-verification`, `/forgot-password`, `/reset-password`, `/change-password` |
| **Auth Service** | [`backend/app/auth/service.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/auth/service.py) | `class AuthService` | Core domain service managing registration, hashing, token issuance, Redis blacklisting, and invitations |
| **Security Utilities** | [`backend/app/auth/security.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/auth/security.py) | `get_password_hash()`, `verify_password()`, `create_access_token()` | Bcrypt password hashing (cost=12), JWT creation, password policy validation |
| **Dependencies** | [`backend/app/auth/deps.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/auth/deps.py) | `get_current_user()`, `class RequireRole` | FastAPI dependency injection extracting user from JWT, checking Redis blacklist, and enforcing role requirements |
| **User Management** | [`backend/app/api/v1/users.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/api/v1/users.py) | `router = APIRouter(prefix="/users")` | Organization user directory, direct provisioning (`POST /`), invitation dispatch (`POST /invite`), session revocation, role updates |
| **Organization API** | [`backend/app/api/v1/organizations.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/api/v1/organizations.py) | `get_my_organization()` | Endpoint `GET /organizations/my` returning current user's organization with UUID serialization |
| **Transactional Email** | [`backend/app/common/email.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/common/email.py) | `class EmailService` | Async SMTP delivery for email verification, password reset, and organization invitations |
| **Redis Cache** | [`backend/app/common/redis.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/common/redis.py) | `get_redis_client()` | Async Redis client pool for rate limiting, session blacklist, and token caching |

### 2.2 Security & Token Lifecycle

1. **Access Tokens:**
   - Standard: Signed JWT (`HS256`, algorithm defined by `settings.jwt_algorithm`).
   - Lifespan: 30 minutes (`settings.access_token_expire_minutes = 30`, 1800s).
   - Claims: `sub` (User UUID), `email`, `role`, `org_id`, `exp`, `jti`.
2. **Refresh Tokens:**
   - Generation: Cryptographically random 32-byte urlsafe string (`secrets.token_urlsafe(32)`).
   - Lifespan: 7 days (`settings.refresh_token_expire_days = 7`, 604800s).
   - Storage: Redis key `auth:refresh:{token}` storing JSON `{"user_id": ..., "family": ...}`.
   - Rotation & Replay Defense: Every call to `POST /api/v1/auth/refresh` consumes the old refresh token and issues a new one. If an already-consumed token is presented, the entire token family is revoked immediately.
3. **Session Revocation & Token Blacklist:**
   - Logout: `POST /api/v1/auth/logout` adds access token `jti` to Redis key `auth:revoked:{token}` with TTL matching remaining token expiration.
   - Admin Session Revocation: `POST /api/v1/users/{id}/revoke-sessions` increments user-level revocation timestamp in Redis `auth:user_revoked:{user_id}`, invalidating all active tokens for that user immediately.
4. **Brute-Force & Rate Limiting:**
   - Login: Max 5 consecutive failed attempts per username within 15 minutes. Upon 5 failures, key `auth:lockout:{username}` locks the account for 15 minutes.
   - Resend Verification: 60-second cooldown per email address.

---

## 3. Current Five-Role RBAC Permission Matrix

### 3.1 Five Canonical Roles Definition
Defined in [`backend/app/users/models.py:22`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/users/models.py#L22):
- `Role.ADMIN = "ADMIN"`
- `Role.SECURITY_ANALYST = "SECURITY_ANALYST"`
- `Role.AUDITOR = "AUDITOR"`
- `Role.AGENT_OPERATOR = "AGENT_OPERATOR"`
- `Role.VIEWER = "VIEWER"`

### 3.2 Granular Permissions Matrix

| Capability / Resource Domain | Endpoint / Path | ADMIN | SECURITY_ANALYST | AUDITOR | AGENT_OPERATOR | VIEWER | Backend Enforcement File |
|---|---|:---:|:---:|:---:|:---:|:---:|---|
| **Dashboard / Analytics** | `GET /dashboard`, `GET /analytics/*` | **ALLOW** | **ALLOW** | **ALLOW** | DENIED | DENIED | `analytics.py:31` (`ANALYTICS_ROLES`) |
| **Policies (View / Simulate)** | `GET /policies`, `POST /simulate` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | `policies.py:31` (`POLICY_READ_ROLES`) |
| **Policies (Create / Edit / Publish)**| `POST`, `PATCH /policies/*` | **ALLOW** | **ALLOW** | DENIED | DENIED | DENIED | `policies.py:32` (`POLICY_WRITE_ROLES`) |
| **Risk Engine (View)** | `GET /risk/*`, `POST /evaluate` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | `risk.py:28` (`RISK_READ_ROLES`) |
| **Risk Engine (Configure / Update)** | `POST /risk/config/versions` | **ALLOW** | **ALLOW** | DENIED | DENIED | DENIED | `risk.py:35` (`RISK_WRITE_ROLES`) |
| **Agents (View)** | `GET /agents`, `GET /agents/{id}` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | `agents.py:60` (`get_current_user`) |
| **Agents (Create / Edit Lifecycle)** | `POST`, `PATCH /agents/*` | **ALLOW** | DENIED | DENIED | **ALLOW** | DENIED | `agents.py:30, 98` (`ADMIN, AGENT_OPERATOR`) |
| **Tools (View)** | `GET /tools`, `GET /tools/{id}` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | `tools.py:59` (`get_current_user`) |
| **Tools (Create / Publish Version)** | `POST`, `PATCH /tools/*` | **ALLOW** | **ALLOW** | DENIED | DENIED | DENIED | `tools.py:30, 97` (`ADMIN, SECURITY_ANALYST`) |
| **Agent Runs (View List & Detail)** | `GET /runs`, `GET /runs/{id}` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | DENIED | `runs.py:58, 86` (BFF & Edge 403) |
| **Agent Runs (Start / Update Status)**| `POST /runs`, `PATCH /runs/{id}` | **ALLOW** | DENIED | DENIED | **ALLOW** | DENIED | `runs.py:32, 110` (`ADMIN, AGENT_OPERATOR`) |
| **Tool Invocation** | `POST /runs/{id}/invoke-tool` | **ALLOW** | DENIED | DENIED | **ALLOW** | DENIED | `runs.py:138` (`ADMIN, AGENT_OPERATOR`) |
| **Approvals (View Queue)** | `GET /governance/approvals` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | DENIED | `governance.py:53` |
| **Approvals (Decide / Gate)** | `POST /governance/approvals/{id}/decide` | **ALLOW** | **ALLOW** | DENIED | DENIED | DENIED | `governance.py:103` (`ADMIN, SECURITY_ANALYST`) |
| **Forensics & Audit Logs** | `GET /audit/logs`, `/forensics` | **ALLOW** | **ALLOW** | **ALLOW** | DENIED | DENIED | `audit.py:53`, BFF Route Proxy |
| **Sensitive Data Reveal** | Plaintext Drawer Payload Reveal | **ALLOW** | **ALLOW** | DENIED | DENIED | DENIED | `permissions.ts:330` |
| **Organization Profile** | `GET /organizations/my` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | `organizations.py:30` (`get_current_user`) |
| **User Directory (View Roster)** | `GET /users` | **ALLOW** | **ALLOW** | **ALLOW** | DENIED | DENIED | `users.py:114` |
| **User Provisioning / Invite** | `POST /users`, `POST /users/invite`| **ALLOW** | DENIED | DENIED | DENIED | DENIED | `users.py:159, 192` (`ADMIN` only) |
| **User Role & Status Updates** | `PATCH /users/{id}` | **ALLOW** | DENIED | DENIED | DENIED | DENIED | `users.py:253` (`ADMIN` only) |
| **User Session Revocation** | `POST /users/{id}/revoke-sessions` | **ALLOW** | DENIED | DENIED | DENIED | DENIED | `users.py:217` (`ADMIN` only) |
| **Platform Settings** | `GET`, `PATCH /settings` | **ALLOW** | DENIED | DENIED | DENIED | DENIED | `permissions.ts:179` (`ADMIN` only) |

### 3.3 Default Landing Routes
Defined in [`frontend/src/lib/permissions.ts:260`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/frontend/src/lib/permissions.ts#L260):
- `ADMIN`, `SECURITY_ANALYST`, `AUDITOR` $\rightarrow$ `/dashboard`
- `AGENT_OPERATOR` $\rightarrow$ `/runs`
- `VIEWER` $\rightarrow$ `/agents`

---

## 4. Current Organization & Tenant Model

### 4.1 Schema Relationship
Defined in [`backend/app/users/models.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/users/models.py):

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ USERS : "has many"
    ORGANIZATIONS {
        uuid id PK
        string name
        string slug UK
        enum status
        datetime created_at
        datetime updated_at
    }
    USERS {
        uuid id PK
        uuid organization_id FK
        string email UK
        string password_hash
        string display_name
        enum role
        enum status
        boolean is_verified
        datetime last_login_at
    }
```

### 4.2 Structural Characteristics
1. **Single-Tenant Binding per User Account:**  
   `User.organization_id` is a non-nullable foreign key directly on the `users` table. There is no `memberships` or `user_organizations` join table. A user belongs to **exactly one organization**.
2. **Global Email Uniqueness:**  
   `ix_users_email` enforces uniqueness across the entire `users` table. An email cannot be registered more than once across different organizations.
3. **Database-Level Partitioning:**  
   Every domain entity (`agents`, `tools`, `policies`, `runs`, `audit_events`, `risk_configs`) contains an `organization_id: UUID` foreign key.
4. **Application Boundary Enforcement:**  
   All FastAPI endpoints resolve `current_user.organization_id` from the authenticated session and inject it directly into SQLAlchemy `where()` clauses. Clients are prohibited from supplying an `organization_id` query parameter (enforced in `check_no_tenant_override`).

---

## 5. Current User Registration & Onboarding Sequence

```mermaid
sequenceDiagram
    autonumber
    actor User as New User
    participant Browser as Frontend /register
    participant BFF as Next.js BFF Route
    participant API as FastAPI Backend
    participant DB as PostgreSQL
    participant Redis as Redis Cache
    participant SMTP as Email Service

    User->>Browser: Enters email, name, password, [org_name], [invite_token]
    Browser->>BFF: POST /api/auth/register (with X-Veridex-Request)
    BFF->>API: POST /api/v1/auth/register

    alt With Invitation Token
        API->>Redis: GET auth:invite:{token}
        Redis-->>API: {email, organization_id, role, invited_by}
        API->>API: Validate email matches invite token
        API->>Redis: DEL auth:invite:{token} (Consume single-use)
        API->>DB: Check duplicate email
        API->>DB: INSERT INTO users (org_id, role=invite_role, is_verified=false)
    else With organization_name (Self-Signup)
        API->>DB: Check duplicate email
        API->>DB: SELECT Organization by slug (or INSERT new Organization)
        API->>DB: INSERT INTO users (org_id, role=VIEWER, is_verified=false)
        Note over API,DB: CRITICAL DEFECT: Self-signup creator gets VIEWER, not ADMIN!
    else Neither provided
        API->>DB: SELECT first active Organization (limit 1)
        API->>DB: INSERT INTO users (org_id, role=VIEWER, is_verified=false)
        Note over API,DB: CRITICAL DEFECT: Silently dumps user into arbitrary tenant!
    end

    API->>Redis: SETEX auth:verify_email:{verify_token} (24h)
    API->>SMTP: send_verification_email(to_email, verify_token)
    API-->>BFF: 201 Created (UserResponse, email_delivered)
    BFF-->>Browser: 201 Created
    Browser->>User: Displays "Verification Dispatched" notice

    User->>Browser: Clicks verification link in email (/verify-email?token=...)
    Browser->>BFF: POST /api/auth/verify-email {token}
    BFF->>API: POST /api/v1/auth/verify-email {token}
    API->>Redis: GET auth:verify_email:{token}
    API->>DB: UPDATE users SET is_verified = true
    API->>Redis: DEL auth:verify_email:{token}
    API-->>Browser: 200 OK ("Verified successfully")
    Browser->>User: Redirects to /login
```

---

## 6. Invitation Workflow Findings

### 6.1 What Currently Exists (`EXISTING`)
- **Backend Dispatch:** `POST /api/v1/users/invite` in [`backend/app/api/v1/users.py:188`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/api/v1/users.py#L188).
- **Admin RBAC Enforcement:** Restricted strictly to `Role.ADMIN`.
- **Token Generation:** 32-byte urlsafe string generated via `secrets.token_urlsafe(32)`.
- **Payload & Expiration:** Cached in Redis key `auth:invite:{token}` with payload `{"email", "organization_id", "role", "invited_by"}` and TTL of 7 days (`settings.invitation_expire_days * 86400`).
- **Transactional Email:** [`backend/app/common/email.py:342`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/common/email.py#L342) dispatches branded HTML/plain-text invitation email containing link:  
  `${settings.frontend_base_url}/register?invite={invite_token}&email={to_email}`.
- **Frontend Workbench UI:** [`frontend/src/app/users/page.tsx:209`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/frontend/src/app/users/page.tsx#L209) includes an "Invite User" modal with role selector and copyable invite link.
- **Registration Acceptance:** [`backend/app/auth/service.py:130`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/auth/service.py#L130) verifies invitation token, matches email, assigns specified role, attaches user to the organization, and consumes the token.
- **Test Coverage:** Verified by automated tests in `backend/tests/integration/test_multi_user_auth.py:278` (`test_admin_invitation_workflow`).

### 6.2 Identified Gaps & Deficiencies (`MISSING` / `RISK`)
1. **No Database Persistence (`MISSING`):**  
   Invitations exist exclusively in Redis. If Redis restarts, evicts keys under memory pressure, or crashes, all pending invitations are permanently lost without recovery.
2. **No Pending Invitations List (`MISSING`):**  
   There is no endpoint (`GET /api/v1/users/invitations`) or frontend table showing pending invitations. Administrators cannot view who has been invited, when the invite expires, or whether it has been accepted.
3. **No Invitation Revocation / Resend (`MISSING`):**  
   Administrators cannot cancel/revoke an invitation before it expires (`DELETE /users/invitations/{id}`), nor resend an invite email (`POST /users/invitations/{id}/resend`).
4. **Existing Users Cannot Accept Invitations (`INCONSISTENT` / `RISK`):**  
   Both `POST /users/invite` and `POST /auth/register` check:
   ```python
   stmt = select(User).where(User.email == email_clean)
   if (await db.execute(stmt)).scalar_one_or_none():
       raise HTTPException(409, "User with this email address already exists")
   ```
   If a user is already registered (e.g., in their own personal workspace), an administrator cannot invite them to join the organization.

---

## 7. Feasibility Evaluation of Product Direction

The approved product direction mandates supporting two modes in **one unified application, database, and codebase**:

```mermaid
flowchart TD
    subgraph Shared Platform
        AuthCore["Shared Auth Core (FastAPI + JWT + Redis)"]
        RBACCore["Shared 5-Role RBAC Model"]
        GovEngine["Policy, Risk, Audit & Governance Engines"]
        DB["PostgreSQL (Organizations, Users, Entities)"]
    end

    UserReg["User Registration / Onboarding"] --> ModeCheck{"Mode Selection"}

    ModeCheck -->|"Individual Mode (Self-Signup)"| IndMode["Individual Workspace Mode"]
    IndMode --> PersonalOrg["Creates Personal Organization"]
    IndMode --> OwnerAdmin["Assigns Owner Role: ADMIN"]
    IndMode --> FullAccess["Full Platform Access (Agents, Tools, Policies)"]
    IndMode --> LaterInvite["Can invite additional users later"]

    ModeCheck -->|"Multi-User Org Mode (Admin Invite)"| OrgMode["Organization Member Mode"]
    OrgMode --> AdminInv["Admin invites employee via email"]
    OrgMode --> RoleBound["Role bound by Admin (Analyst, Operator, Viewer, etc.)"]
    OrgMode --> AcceptInvite["Accepts Invite & Sets Password"]
    OrgMode --> OrgMember["Attached to Org with Assigned Role"]

    PersonalOrg --> DB
    OwnerAdmin --> RBACCore
    OrgMember --> DB
    RoleBound --> RBACCore
    AuthCore --> DB
    RBACCore --> GovEngine
```

### 7.1 Individual Mode (Single-User Operation)
- **Feasibility:** **100% FEASIBLE** with minimal adjustments.
- **How it works:**
  - An individual registers on `/register` without an invitation token.
  - They provide an optional organization/workspace name (e.g., "John's Workspace" or defaults to `"{DisplayName}'s Workspace"`).
  - The backend creates the `Organization` record.
  - **Adjustment Required:** The backend assigns `role = Role.ADMIN` to the creator (currently sets `Role.VIEWER`).
  - As `ADMIN`, the user has full access to all 13 navigation pages, can configure policies, register agents and tools, simulate risks, view audit logs, and can later invite colleagues via the existing Admin invitation workflow.
- **Architectural Impact:** Zero new tables required. Purely a backend role-assignment fix in `AuthService.register_user`.

### 7.2 Multi-User Organization Mode
- **Feasibility:** **100% FEASIBLE** with invitation workflow hardening.
- **How it works:**
  - Organization Administrator navigates to `/users`.
  - Clicks "Invite User", enters email and selects one of the 5 roles (`ADMIN`, `SECURITY_ANALYST`, `AUDITOR`, `AGENT_OPERATOR`, `VIEWER`).
  - An invitation record is created and an email is dispatched.
  - Invitee clicks the link, enters display name and password.
  - Invitee is attached to the organization with the exact role chosen by the Admin.
  - The assigned role determines navigation visibility and API permissions across the entire platform.
- **Architectural Impact:** Highly feasible. Requires introducing a persistent `invitations` table to track invitation lifecycles, and supporting pending invitation list/cancellation in the UI.

---

## 8. Security Findings & Risk Audit

| ID | Severity | Finding | Root Cause | Impact | Recommended Remediation |
|---|---|---|---|---|---|
| **SEC-A01** | **HIGH** | Self-Signup Lockout (Creator becomes VIEWER) | `backend/app/auth/service.py:208` hardcodes `role=Role.VIEWER` when registering without invite | Users creating a new workspace cannot manage or use their own platform | Set `role=Role.ADMIN` when creating a new organization during self-signup |
| **SEC-A02** | **HIGH** | Default Tenant Collision Leak | `backend/app/auth/service.py:188` queries `select(Organization).limit(1)` if org name omitted | Multiple unrelated users get dumped into the first existing organization | Require an organization name or generate a dedicated personal workspace per registrant |
| **SEC-A03** | **HIGH** | Exposed QA Quick Access in Production UI | `frontend/src/app/login/page.tsx:250` renders QA buttons unconditionally | Hardcoded demo credentials visible and clickable in all builds | Gate QA buttons with `process.env.NODE_ENV !== "production"` |
| **SEC-A04** | **MEDIUM** | Ephemeral Invitation Storage | Invitations stored solely in Redis without database persistence | Redis flush or eviction deletes all pending invitations silently | Introduce a persistent `invitations` database table |
| **SEC-A05** | **MEDIUM** | No Pending Invitation Auditing or Cancellation | No API endpoints to list or revoke pending invites | Admins cannot view pending invites or revoke accidental/compromised invites | Implement `GET /api/v1/users/invitations` and `DELETE /api/v1/users/invitations/{id}` |
| **SEC-A06** | **MEDIUM** | Existing Users Blocked from Accepting Invites | Global email uniqueness and strict `409 Conflict` in `users/invite` | Users with personal accounts cannot join company organizations | Support invitation acceptance for existing users by transferring or associating org |
| **SEC-A07** | **LOW** | Sole Administrator Protection (Verified Sound) | `backend/app/api/v1/users.py:281` checks `active_admins <= 1` | Verified protected against self-demotion and self-deactivation | Maintain existing check; no change required |

---

## 9. Development vs. Production Authentication Architecture

### Current State
1. **QA Seed Data:** Created by [`backend/scripts/seed_qa_data.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/scripts/seed_qa_data.py). Creates `Veridex Enterprise Tenant` (`slug: veridex-enterprise`) and 5 accounts with `password: AdminPass123!`.
2. **Frontend QA Buttons:** `frontend/src/app/login/page.tsx` defines static array `QA_DEMO_ACCOUNTS` and renders 5 buttons that prefill credentials.

### Recommended Clean Separation
1. **Backend Seed Guard:**
   - Modify `seed_qa_data.py` to abort immediately if `settings.environment == "production"`.
2. **Frontend UI Guard:**
   - In `frontend/src/app/login/page.tsx`, wrap the QA Quick Access section:
   ```tsx
   {process.env.NODE_ENV !== "production" && (
     <div className="mt-6 pt-5 border-t border-gray-800/80">
       {/* QA Quick Access buttons */}
     </div>
   )}
   ```
3. **Production Lifespan Check:**
   - Existing check in `backend/app/main.py:21` (SEC-05) already enforces that `settings.environment == "production"` rejects debug mode and weak secret keys.

---

## 10. Database & Migration Impact Analysis

### 10.1 Existing Tables (Unchanged)
- `organizations` — No changes required.
- `users` — No structural changes required (`organization_id`, `email`, `role`, `status`, `is_verified` remain intact).
- All governance, policy, risk, tool, and agent tables remain unchanged.

### 10.2 Proposed New Table: `invitations`
To graduate invitations from ephemeral Redis keys to enterprise persistence:

```sql
CREATE TABLE invitations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL,
    invited_by_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash VARCHAR(255) NOT NULL UNIQUE,
    status VARCHAR(50) NOT NULL DEFAULT 'PENDING', -- PENDING, ACCEPTED, REVOKED, EXPIRED
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ix_invitations_org_status ON invitations (organization_id, status);
CREATE INDEX ix_invitations_email ON invitations (email);
CREATE UNIQUE INDEX ix_invitations_pending_email ON invitations (organization_id, lower(email)) WHERE status = 'PENDING';
```

### 10.3 Compatibility & Rollback Considerations
- Adding the `invitations` table is purely additive; it does not touch existing rows in `users` or `organizations`.
- Zero risk to existing user sessions, passwords, or data assets.
- Rollback is trivial: `DROP TABLE invitations;`.

---

## 11. Proposed Target Architecture & API Contracts

*(Note: All specifications below are design proposals for subsequent implementation after review.)*

### 11.1 Proposed Backend Endpoints

#### 1. `POST /api/v1/users/invite` (Update to write to DB)
- **Role:** `ADMIN`
- **Request Body:**
  ```json
  {
    "email": "analyst@company.com",
    "role": "SECURITY_ANALYST"
  }
  ```
- **Response Body (201 Created):**
  ```json
  {
    "id": "c1f7a2d8-...",
    "email": "analyst@company.com",
    "role": "SECURITY_ANALYST",
    "status": "PENDING",
    "expires_at": "2026-12-06T10:00:00Z",
    "invitation_token": "abc123xyz...",
    "message": "Invitation dispatched successfully"
  }
  ```

#### 2. `GET /api/v1/users/invitations` (Proposed New Endpoint)
- **Role:** `ADMIN, SECURITY_ANALYST, AUDITOR`
- **Query Params:** `status=PENDING|ACCEPTED|REVOKED|EXPIRED`
- **Response Body (200 OK):**
  ```json
  [
    {
      "id": "c1f7a2d8-...",
      "email": "analyst@company.com",
      "role": "SECURITY_ANALYST",
      "status": "PENDING",
      "invited_by": "System Administrator",
      "created_at": "2026-11-29T10:00:00Z",
      "expires_at": "2026-12-06T10:00:00Z"
    }
  ]
  ```

#### 3. `DELETE /api/v1/users/invitations/{invitation_id}` (Proposed New Endpoint)
- **Role:** `ADMIN`
- **Response Body (200 OK):**
  ```json
  {
    "message": "Invitation revoked successfully"
  }
  ```

#### 4. `POST /api/v1/users/invitations/{invitation_id}/resend` (Proposed New Endpoint)
- **Role:** `ADMIN`
- **Response Body (200 OK):**
  ```json
  {
    "message": "Invitation email resent successfully"
  }
  ```

#### 5. `GET /api/v1/auth/invitations/{token}` (Proposed Public Token Verification)
- **Authentication:** None (Public)
- **Response Body (200 OK):**
  ```json
  {
    "valid": true,
    "email": "analyst@company.com",
    "organization_name": "Acme Corp",
    "role": "SECURITY_ANALYST",
    "expires_at": "2026-12-06T10:00:00Z"
  }
  ```

### 11.2 Proposed Frontend Enhancements
1. **User Management (`/users`):**
   - Add a "Pending Invitations" sub-tab or table below the active users directory.
   - Display pending invitee email, invited role, expiration date, and actions ("Resend", "Revoke", "Copy Link").
2. **Registration Page (`/register`):**
   - When opened with `?invite={token}&email={email}`, display an informative banner:
     *"You've been invited to join **Acme Corp** as a **Security Analyst**"*.
   - Disable/lock the email input field to the invited email to prevent address mismatch errors.
   - Hide the `organization_name` input field since the organization is already determined by the invite.
3. **Login Page (`/login`):**
   - Wrap "QA Quick Access" in `{process.env.NODE_ENV !== "production" && ...}`.

---

## 12. List of Existing Features (DO NOT REBUILD)

The following components are fully implemented, verified by automated tests, and **must remain untouched**:

1. **Password Hashing & Strength Validator:** [`backend/app/auth/security.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/auth/security.py) (Bcrypt cost 12, 5-rule password strength enforcement).
2. **JWT Token Issuance & Refresh Rotation:** [`backend/app/auth/service.py:340, 380`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/auth/service.py).
3. **Session Revocation & Redis Blacklisting:** [`backend/app/auth/service.py:440, 772`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/auth/service.py).
4. **Email Verification System:** [`backend/app/auth/service.py:248`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/auth/service.py), [`backend/app/common/email.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/common/email.py).
5. **Password Reset Workflow:** [`backend/app/auth/service.py:530, 580`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/auth/service.py).
6. **Edge Middleware & Cookie Decryption:** [`frontend/src/middleware.ts`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/frontend/src/middleware.ts), [`frontend/src/lib/session.ts`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/frontend/src/lib/session.ts).
7. **BFF Reverse Proxy with CSRF & Role Guards:** [`frontend/src/app/api/bff/[...path]/route.ts`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/frontend/src/app/api/bff/[...path]/route.ts).
8. **Five-Role Permission Matrix & Route Registry:** [`frontend/src/lib/permissions.ts`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/frontend/src/lib/permissions.ts).
9. **Sole Administrator Protection:** [`backend/app/api/v1/users.py:281`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/api/v1/users.py#L281).
10. **Organization UUID Serialization:** [`backend/app/api/v1/organizations.py`](file:///c:/Users/sidar/OneDrive/Desktop/veridex/backend/app/api/v1/organizations.py).

---

## 13. Audit Classification of Findings

| Subsystem / Feature | Status | Classification | Evidence File(s) |
|---|---|:---:|---|
| User registration with email verification | Complete | **EXISTING** | `auth/service.py`, `test_multi_user_auth.py:71` |
| Password reset & recovery | Complete | **EXISTING** | `auth/service.py:530`, `test_auth_security.py:70` |
| Token refresh rotation & replay defense | Complete | **EXISTING** | `auth/service.py:380`, `test_auth_security.py:40` |
| Session revocation by Admin | Complete | **EXISTING** | `users.py:213`, `test_multi_user_auth.py:354` |
| Sole Admin deactivation/demotion block | Complete | **EXISTING** | `users.py:277`, `test_multi_user_auth.py:397` |
| Five-role route authorization | Complete | **EXISTING** | `permissions.ts`, `RequireRole` across all routers |
| Tenant query scoping | Complete | **EXISTING** | All queries filter `where(Entity.organization_id == org_id)` |
| Admin invite generation & email dispatch | Operational | **PARTIAL** | `users.py:188`, `email.py:342` (Redis only, no DB model) |
| Pending invitations list | Absent | **MISSING** | No endpoint or frontend table exists |
| Invitation revocation / resend | Absent | **MISSING** | No endpoints exist |
| Individual mode self-signup role assignment | Flawed | **INCONSISTENT** | `auth/service.py:208` assigns `Role.VIEWER` instead of `ADMIN` |
| Omitted organization tenant fallback | Flawed | **RISK** | `auth/service.py:188` attaches user to first random org |
| QA Quick Access buttons production gating | Ungated | **RISK** | `login/page.tsx:250` statically rendered in client bundle |

---

## 14. Implementation Plan & Dependency Order

When authorized, implementation should proceed in four focused phases:

```mermaid
graph TD
    P1["Phase 1: Individual Mode & Registration Security Fixes<br/>- Self-signup creator assigned ADMIN<br/>- Disallow silent attachment to arbitrary org<br/>- Gate QA Quick Access on frontend"]
    P2["Phase 2: Persistent Invitations Data Model & Alembic Migration<br/>- Create invitations table<br/>- Define Invitation SQLAlchemy model<br/>- Alembic migration script"]
    P3["Phase 3: Invitation Management APIs<br/>- GET /api/v1/users/invitations (list pending)<br/>- DELETE /api/v1/users/invitations/{id} (revoke)<br/>- POST /api/v1/users/invitations/{id}/resend (resend)<br/>- GET /api/v1/auth/invitations/{token} (verify token)"]
    P4["Phase 4: Frontend Invitations Workbench & Acceptance UI<br/>- Pending Invitations table in /users<br/>- Smart Invite Banner & locked email on /register<br/>- BFF proxy route mappings"]

    P1 --> P2
    P2 --> P3
    P3 --> P4
```

---

## 15. Conclusion & Architecture Decision Answers

### Can the selected architecture be implemented without replacing the existing authentication system?
**YES.** The current authentication engine, JWT handling, password hashing, token rotation, Edge middleware, and BFF proxy are fully sound and require **no architectural replacement**.

### What is the minimum required implementation scope?
1. Update `AuthService.register_user` so self-signup workspace creators receive `Role.ADMIN` instead of `Role.VIEWER`.
2. Add the `invitations` table via Alembic to persist invitations beyond Redis TTL.
3. Add `GET /users/invitations`, `DELETE /users/invitations/{id}`, and `POST /users/invitations/{id}/resend` endpoints.
4. Render pending invitations in `/users` and gate QA Quick Access buttons on `/login`.

### What database changes are necessary?
Exactly one new table: `invitations`. Zero alterations to existing tables or relationships.

### What are the highest-risk changes?
1. Ensuring invitation token consumption remains strictly single-use and atomic.
2. Preventing cross-tenant invitation leakage.
3. Handling existing registered email addresses gracefully when invited to another organization.

### What should be implemented first?
**Phase 1 (Individual Mode & Registration Security Fixes):** Ensuring newly registered workspace owners receive `ADMIN` so self-signup works immediately without locking users out.


---

## 16. Implementation & Verification Audit (Completed)

All five approved workstreams have been fully implemented, validated, and verified:

### Implemented Capabilities

1. **Workstream A: Individual Onboarding & Workspace Creation**
   - Self-registration without an invitation token automatically creates a dedicated personal workspace (`"{displayName}'s Workspace"` or provided custom name).
   - Creator is assigned `Role.ADMIN` within the same transaction.
   - Removed arbitrary fallback to existing organization records (`Organization.limit(1)`).
   - Account created with `is_verified = False` and dispatches email verification token.

2. **Workstream B: Production QA Seed & Quick Access Controls**
   - Added production guard to `backend/scripts/seed_qa_data.py`: raises `RuntimeError` if environment is `production`.
   - Wrapped QA Quick Access login block in `frontend/src/app/login/page.tsx` with `process.env.NODE_ENV !== "production"`.

3. **Workstream C: Database-Backed Persistent Invitations**
   - Created and executed Alembic migration `backend/alembic/versions/a71d8e2c3b4f_add_invitations_table.py` (`down_revision = "f60c3e7b0d51"`).
   - Added `invitations` table with columns `id`, `organization_id`, `email`, `role`, `invited_by_id`, `token_hash`, `status`, `expires_at`, `created_at`, `updated_at`.
   - Partial unique index on `(organization_id, email)` WHERE `status = 'PENDING'`.
   - Linear migration head verified: `a71d8e2c3b4f (head)`.

4. **Workstream D: Invitation Token Security & Acceptance Protocol**
   - High-entropy URL-safe token generated via `secrets.token_urlsafe(32)`.
   - Raw tokens are never persisted in the database; only SHA-256 digests (`token_hash = hash_invitation_token(raw_token)`) are stored.
   - Public token validation via `GET /api/v1/auth/invitations/{token}` and Next.js BFF proxy `/api/auth/invitations/[token]`.
   - Registration acceptance utilizes pessimistic row locking (`with_for_update()`) to prevent race conditions.
   - Client role tampering strictly prevented: role is enforced server-side from `invitation.role`.

5. **Workstream E: Existing User Handling & Single-Org Policy**
   - Same-organization duplicate invitation returns HTTP 409: `"A user with this email is already a member of your organization."`
   - Cross-organization invitation returns HTTP 409: `"This email is already registered to another organization. VERIDEX single-organization model does not allow automatic account transfer. The user must use a separate email."`
   - Active pending invitation duplicate returns HTTP 409: `"An active invitation for this email already exists in your organization. You can resend or revoke it."`

6. **Workstream F: Frontend Workbench & Registration UI**
   - `/users` workbench features "Organization Invitations" management table with filter by status (`ALL`, `PENDING`, `ACCEPTED`, `REVOKED`, `EXPIRED`).
   - Supports 1-click token resend (with token rotation and clipboard copy) and invitation revocation.
   - `/register` smart invitation banner displaying inviting organization and assigned role, email field lock, and optional workspace name for individual mode.

### Verification Summary
- **Backend Tests:** 39 passed in 62s (`test_onboarding_and_invitations.py`, `test_multi_user_auth.py`, `test_organizations_api.py`, `test_user_management_api.py`, `test_auth_security.py`, `test_email_verification_delivery.py`).
- **Frontend Tests:** 10/10 test suites passed (`test-onboarding-and-invitations.mjs`, `test-login-hydration-and-profile.mjs`, `test-phase-9-1` through `9-7`, `test-route-handlers`).
- **TypeScript & Lint:** 0 type errors (`tsc --noEmit`), 0 lint warnings (`eslint`).
- **Next.js Production Build:** All 34 application routes compiled successfully.
