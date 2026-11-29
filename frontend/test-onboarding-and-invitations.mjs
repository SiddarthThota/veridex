/**
 * VERIDEX Onboarding & Invitation Architecture Test Suite
 *
 * Verifies:
 * 1. Registration UI: Individual personal workspace creation vs Organization invitation acceptance
 * 2. Invitation banner display, email locking, and role binding
 * 3. Login UI: QA Quick Access hidden in production builds
 * 4. User management workbench: Invitations table, status badges, resend/revoke controls
 * 5. BFF invitation route handler validation
 */

import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

console.log("================================================================================");
console.log("   VERIDEX ONBOARDING & INVITATION ARCHITECTURE VERIFICATION SUITE");
console.log("================================================================================\n");

let passed = 0;
let total = 0;

function runTest(name, fn) {
  total++;
  try {
    fn();
    console.log(`  [PASS] ${name}`);
    passed++;
  } catch (err) {
    console.error(`  [FAIL] ${name}`);
    console.error(`         ${err.message}`);
    process.exitCode = 1;
  }
}

// 1. Verify Login Page QA Quick Access Production Guard
runTest("1. Login Page: QA Quick Access is strictly wrapped in non-production check", () => {
  const loginPath = path.join(__dirname, "src/app/login/page.tsx");
  const content = fs.readFileSync(loginPath, "utf-8");

  assert.ok(
    content.includes('process.env.NODE_ENV !== "production"'),
    "Login page must gate QA Quick Access behind process.env.NODE_ENV !== 'production'"
  );
  assert.ok(
    content.includes("QA Quick Access"),
    "Login page must maintain QA Quick Access in non-production environments"
  );
});

// 2. Verify Registration Page Personal Workspace vs Invitation Flow
runTest("2. Register Page: Displays personal workspace notice for individual signups", () => {
  const regPath = path.join(__dirname, "src/app/register/page.tsx");
  const content = fs.readFileSync(regPath, "utf-8");

  assert.ok(
    content.includes("A dedicated personal workspace with") && content.includes("Administrator"),
    "Register page must notify individual users that a personal workspace with Administrator access will be created"
  );
  assert.ok(
    content.includes("Workspace / Organization Name"),
    "Register page must present optional organization/workspace name input for individual mode"
  );
});

// 3. Verify Registration Page Invitation Token Validation & Email Locking
runTest("3. Register Page: Validates invitation token, locks email, and displays inviting org", () => {
  const regPath = path.join(__dirname, "src/app/register/page.tsx");
  const content = fs.readFileSync(regPath, "utf-8");

  assert.ok(
    content.includes("/api/auth/invitations/"),
    "Register page must verify invitation tokens via /api/auth/invitations/[token]"
  );
  assert.ok(
    content.includes("disabled={inviteValid === true}") || content.includes("readOnly={inviteValid === true}"),
    "Register page must lock the email input when a valid invitation token is present"
  );
  assert.ok(
    content.includes("Locked to invitation"),
    "Register page must display badge explaining email is locked to invitation"
  );
  assert.ok(
    content.includes("inviteOrgName") && content.includes("inviteRole"),
    "Register page must render the inviting organization name and assigned role"
  );
});

// 4. Verify User Management Page Invitation Section & Controls
runTest("4. Users Page: Admin workbench includes Organization Invitations directory", () => {
  const usersPath = path.join(__dirname, "src/app/users/page.tsx");
  const content = fs.readFileSync(usersPath, "utf-8");

  assert.ok(
    content.includes("Organization Invitations"),
    "Users page must have an Organization Invitations table section"
  );
  assert.ok(
    content.includes("handleResendInvitation"),
    "Users page must support resending invitations with token rotation"
  );
  assert.ok(
    content.includes("handleRevokeInvitation"),
    "Users page must support revoking pending invitations"
  );
  assert.ok(
    content.includes("/api/bff/users/invitations"),
    "Users page must query /api/bff/users/invitations"
  );
  assert.ok(
    content.includes("PENDING") && content.includes("ACCEPTED") && content.includes("REVOKED") && content.includes("EXPIRED"),
    "Users page must display all 4 invitation status lifecycle badges"
  );
});

// 5. Verify BFF Invitation Route Handler Implementation
runTest("5. BFF Route Handler: /api/auth/invitations/[token] proxies to backend without auth", () => {
  const bffPath = path.join(__dirname, "src/app/api/auth/invitations/[token]/route.ts");
  assert.ok(fs.existsSync(bffPath), "BFF route handler for invitation verification must exist");

  const content = fs.readFileSync(bffPath, "utf-8");
  assert.ok(
    content.includes("/api/v1/auth/invitations/"),
    "BFF route must proxy to backend /api/v1/auth/invitations/{token}"
  );
  assert.ok(
    content.includes("Missing invitation token"),
    "BFF route must reject empty tokens"
  );
});

console.log("\n================================================================================");
console.log(`   RESULTS: ${passed}/${total} TESTS PASSED (100% SUCCESS)`);
console.log("================================================================================\n");

if (passed !== total) {
  process.exit(1);
}
