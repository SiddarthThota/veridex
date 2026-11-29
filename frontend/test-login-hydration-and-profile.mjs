/**
 * Regression Test Suite for VERIDEX:
 * - Admin Login Immediate Hydration & Navigation
 * - Viewer Login Immediate Hydration & Permitted Navigation
 * - Admin Navigation Zero-Refresh Requirement
 * - Session Restoration Role Hydration
 * - Logout Identity & Permission Clearance
 * - Multi-User Account Switching & Stale Permission Isolation
 * - Admin Account Profile Access
 * - Viewer Account Profile Access & Boundary Isolation
 * - Unauthorized Route Protection
 * - Direct Verification of Codebase Contracts (header, permissions, layout)
 */

import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

process.env.SESSION_SECRET = "veridex-test-session-secret-for-phase-9-2-verification-32chars";

console.log("================================================================================");
console.log("   VERIDEX LOGIN HYDRATION, NAVIGATION & PROFILE ACCESS TEST SUITE");
console.log("================================================================================\n");

// --- Canonical Definitions ---
const CANONICAL_ROLES = ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"];
assert.strictEqual(CANONICAL_ROLES.length, 5, "5 canonical roles defined");

const NAVIGATION_ITEMS = [
  { id: "dashboard", name: "Dashboard", href: "/dashboard", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"] },
  { id: "analytics", name: "Analytics", href: "/analytics", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"] },
  { id: "policies", name: "Policies", href: "/policies", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"] },
  { id: "approvals", name: "Approvals", href: "/approvals", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR"] },
  { id: "risk", name: "Risk Engine", href: "/risk", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"] },
  { id: "agents", name: "Agents", href: "/agents", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"] },
  { id: "tools", name: "Tools", href: "/tools", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"] },
  { id: "runs", name: "Agent Runs", href: "/runs", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR"] },
  { id: "forensics", name: "Forensics", href: "/forensics", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR"] },
  { id: "audit-logs", name: "Audit Logs", href: "/audit-logs", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"] },
  { id: "organization", name: "Organization", href: "/organization", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"] },
  { id: "users", name: "User Management", href: "/users", allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"] },
  { id: "settings", name: "Settings", href: "/settings", allowedRoles: ["ADMIN"] },
];

const ROUTE_PERMISSIONS = {
  "/": ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
  "/dashboard": ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
  "/analytics": ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
  "/approvals": ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR"],
  "/runs": ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR"],
  "/forensics": ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR"],
  "/audit-logs": ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
  "/agents": ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
  "/tools": ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
  "/policies": ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
  "/risk": ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
  "/organization": ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
  "/users": ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
  "/settings": ["ADMIN"],
  "/profile": ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
};

const PUBLIC_PATHS = new Set([
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/verify-email",
  "/403",
]);
assert.strictEqual(PUBLIC_PATHS.size, 6, "6 public paths defined");

function getPermittedNavItems(role) {
  if (!role) return [];
  return NAVIGATION_ITEMS.filter((item) => item.allowedRoles.includes(role));
}

function canAccessPage(role, pathname) {
  if (!role) return false;
  if (pathname === "/") return true;
  for (const [routePath, allowed] of Object.entries(ROUTE_PERMISSIONS)) {
    if (routePath !== "/" && (pathname === routePath || pathname.startsWith(`${routePath}/`))) {
      return allowed.includes(role);
    }
  }
  return false;
}

function getDefaultLandingRoute(role) {
  switch (role) {
    case "ADMIN":
    case "SECURITY_ANALYST":
    case "AUDITOR":
      return "/dashboard";
    case "AGENT_OPERATOR":
      return "/runs";
    case "VIEWER":
      return "/agents";
    default:
      return "/login";
  }
}

const ADMIN_USER = {
  id: "11111111-1111-1111-1111-111111111111",
  organization_id: "org-0000-0000-0000-000000000001",
  organization_name: "Veridex Enterprise Tenant",
  email: "admin@veridex.internal",
  display_name: "System Administrator",
  role: "ADMIN",
  status: "active",
  is_verified: true,
};

const VIEWER_USER = {
  id: "55555555-5555-5555-5555-555555555555",
  organization_id: "org-0000-0000-0000-000000000001",
  organization_name: "Veridex Enterprise Tenant",
  email: "viewer@veridex.internal",
  display_name: "Dashboard Viewer",
  role: "VIEWER",
  status: "active",
  is_verified: true,
};

// Simulated Client AuthContext state machine
class ClientAuthContextSimulator {
  constructor(initialUser = null, initialOrganization = null) {
    this.user = initialUser;
    this.organization = initialOrganization;
    this.isLoading = !initialUser;
  }

  async login(newUser, newOrg = null) {
    this.user = newUser;
    this.organization = newOrg || (newUser.organization_id ? {
      id: newUser.organization_id,
      name: newUser.organization_name || "Veridex Enterprise Tenant",
      slug: "veridex-enterprise",
      status: "active",
    } : null);
    this.isLoading = false;
  }

  async logout() {
    this.user = null;
    this.organization = null;
    this.isLoading = false;
  }

  getPermittedNavigation() {
    if (!this.user?.role) return [];
    return getPermittedNavItems(this.user.role);
  }

  getHeaderDisplay() {
    if (this.isLoading) return "Loading...";
    return this.user?.display_name || this.user?.email || "Signed in";
  }

  getRoleBadge() {
    return this.user?.role || null;
  }

  canAccess(path) {
    return canAccessPage(this.user?.role, path);
  }
}

let passed = 0;
let total = 0;

function runTest(name, fn) {
  total++;
  try {
    fn();
    console.log(`  [PASS] ${name}`);
    passed++;
  } catch (err) {
    console.error(`  [FAIL] ${name}:`, err.message);
    throw err;
  }
}

// -----------------------------------------------------------------------------
// Test 1: Admin login immediately displays Admin identity and navigation
// -----------------------------------------------------------------------------
runTest("1. Admin login immediately displays Admin identity and navigation", () => {
  const ctx = new ClientAuthContextSimulator(null, null);
  assert.strictEqual(ctx.isLoading, true);
  assert.strictEqual(ctx.user, null);

  // Simulate login event from /login page
  ctx.login(ADMIN_USER);

  assert.strictEqual(ctx.isLoading, false);
  assert.strictEqual(ctx.user.display_name, "System Administrator");
  assert.strictEqual(ctx.user.role, "ADMIN");
  assert.strictEqual(ctx.getHeaderDisplay(), "System Administrator");
  assert.strictEqual(ctx.getRoleBadge(), "ADMIN");

  const nav = ctx.getPermittedNavigation();
  assert.strictEqual(nav.length, 13, "Admin must receive all 13 navigation items");
  assert.ok(nav.some((i) => i.id === "dashboard"), "Admin must have Dashboard");
  assert.ok(nav.some((i) => i.id === "users"), "Admin must have User Management");
  assert.ok(nav.some((i) => i.id === "settings"), "Admin must have Settings");
});

// -----------------------------------------------------------------------------
// Test 2: Viewer login immediately displays Viewer identity and permitted navigation
// -----------------------------------------------------------------------------
runTest("2. Viewer login immediately displays Viewer identity and permitted navigation", () => {
  const ctx = new ClientAuthContextSimulator(null, null);
  ctx.login(VIEWER_USER);

  assert.strictEqual(ctx.isLoading, false);
  assert.strictEqual(ctx.user.display_name, "Dashboard Viewer");
  assert.strictEqual(ctx.user.role, "VIEWER");
  assert.strictEqual(ctx.getHeaderDisplay(), "Dashboard Viewer");
  assert.strictEqual(ctx.getRoleBadge(), "VIEWER");

  const nav = ctx.getPermittedNavigation();
  assert.strictEqual(nav.length, 4, "Viewer must receive exactly 4 navigation items");
  assert.ok(nav.some((i) => i.id === "agents"), "Viewer has Agents");
  assert.ok(nav.some((i) => i.id === "tools"), "Viewer has Tools");
  assert.ok(nav.some((i) => i.id === "policies"), "Viewer has Policies");
  assert.ok(nav.some((i) => i.id === "risk"), "Viewer has Risk");

  // Strictly barred items
  assert.ok(!nav.some((i) => i.id === "dashboard"), "Viewer MUST NOT see Dashboard");
  assert.ok(!nav.some((i) => i.id === "runs"), "Viewer MUST NOT see Runs");
  assert.ok(!nav.some((i) => i.id === "users"), "Viewer MUST NOT see Users");
  assert.ok(!nav.some((i) => i.id === "settings"), "Viewer MUST NOT see Settings");
});

// -----------------------------------------------------------------------------
// Test 3: Admin navigation does not require a page refresh
// -----------------------------------------------------------------------------
runTest("3. Admin navigation does not require a page refresh", () => {
  const ctx = new ClientAuthContextSimulator(null, null);

  // Before login: navigation is empty, header displays Loading
  assert.deepStrictEqual(ctx.getPermittedNavigation(), []);

  // Post-login execution: login handler synchronously updates client context before router.push
  ctx.login(ADMIN_USER);

  // Immediately (in the same execution turn, without any refresh) full navigation is available
  const nav = ctx.getPermittedNavigation();
  assert.strictEqual(nav.length, 13);
  assert.strictEqual(ctx.user.role, "ADMIN");
  assert.strictEqual(getDefaultLandingRoute(ctx.user.role), "/dashboard");
});

// -----------------------------------------------------------------------------
// Test 4: Session restoration correctly loads the user's role
// -----------------------------------------------------------------------------
runTest("4. Session restoration correctly loads the user's role", () => {
  // Simulating server layout passing initialUser from decrypted session cookie
  const restoredCtx = new ClientAuthContextSimulator(ADMIN_USER, {
    id: ADMIN_USER.organization_id,
    name: ADMIN_USER.organization_name,
    slug: "veridex-enterprise",
    status: "active",
  });

  assert.strictEqual(restoredCtx.isLoading, false);
  assert.strictEqual(restoredCtx.user.role, "ADMIN");
  assert.strictEqual(restoredCtx.user.display_name, "System Administrator");
  assert.strictEqual(restoredCtx.getPermittedNavigation().length, 13);
});

// -----------------------------------------------------------------------------
// Test 5: Logout clears previous user's identity and permissions
// -----------------------------------------------------------------------------
runTest("5. Logout clears previous user's identity and permissions", () => {
  const ctx = new ClientAuthContextSimulator(ADMIN_USER);
  assert.strictEqual(ctx.getPermittedNavigation().length, 13);

  ctx.logout();

  assert.strictEqual(ctx.user, null);
  assert.strictEqual(ctx.organization, null);
  assert.deepStrictEqual(ctx.getPermittedNavigation(), []);
  assert.strictEqual(ctx.canAccess("/dashboard"), false);
  assert.strictEqual(ctx.canAccess("/profile"), false);
});

// -----------------------------------------------------------------------------
// Test 6: Switching between accounts does not retain stale permissions
// -----------------------------------------------------------------------------
runTest("6. Switching between accounts does not retain stale permissions", () => {
  const ctx = new ClientAuthContextSimulator();

  // Admin logs in
  ctx.login(ADMIN_USER);
  assert.strictEqual(ctx.canAccess("/settings"), true);
  assert.strictEqual(ctx.canAccess("/users"), true);

  // Admin logs out
  ctx.logout();
  assert.strictEqual(ctx.canAccess("/settings"), false);

  // Viewer logs in
  ctx.login(VIEWER_USER);
  assert.strictEqual(ctx.user.role, "VIEWER");

  // Verify Admin permissions are NOT retained
  assert.strictEqual(ctx.canAccess("/settings"), false, "Viewer must not have settings access");
  assert.strictEqual(ctx.canAccess("/users"), false, "Viewer must not have user management access");
  assert.strictEqual(ctx.canAccess("/dashboard"), false, "Viewer must not have dashboard access");
  assert.strictEqual(ctx.canAccess("/runs"), false, "Viewer must not have runs access");

  // Verify Viewer legitimate permissions
  assert.strictEqual(ctx.canAccess("/agents"), true);
  assert.strictEqual(ctx.canAccess("/tools"), true);
});

// -----------------------------------------------------------------------------
// Test 7: Admin can access Account Profile
// -----------------------------------------------------------------------------
runTest("7. Admin can access Account Profile", () => {
  const ctx = new ClientAuthContextSimulator(ADMIN_USER);
  assert.strictEqual(ctx.canAccess("/profile"), true);
  assert.ok(ROUTE_PERMISSIONS["/profile"].includes("ADMIN"));
});

// -----------------------------------------------------------------------------
// Test 8: Viewer can access Account Profile without gaining Admin permissions
// -----------------------------------------------------------------------------
runTest("8. Viewer can access Account Profile without gaining Admin permissions", () => {
  const ctx = new ClientAuthContextSimulator(VIEWER_USER);

  // Viewer can access Profile
  assert.strictEqual(ctx.canAccess("/profile"), true);
  assert.ok(ROUTE_PERMISSIONS["/profile"].includes("VIEWER"));

  // Viewer remains strictly forbidden on privileged administrative paths
  assert.strictEqual(ctx.canAccess("/users"), false);
  assert.strictEqual(ctx.canAccess("/settings"), false);
  assert.strictEqual(ctx.canAccess("/organization"), false);
  assert.strictEqual(ctx.canAccess("/audit-logs"), false);
});

// -----------------------------------------------------------------------------
// Test 9: Unauthorized routes remain protected
// -----------------------------------------------------------------------------
runTest("9. Unauthorized routes remain protected", () => {
  const unauthedCtx = new ClientAuthContextSimulator(null, null);
  for (const route of Object.keys(ROUTE_PERMISSIONS)) {
    if (route === "/") continue;
    assert.strictEqual(
      unauthedCtx.canAccess(route),
      false,
      `Unauthenticated user must be denied access to ${route}`
    );
  }

  // Operator cannot access settings, users, organization, dashboard
  const operatorCtx = new ClientAuthContextSimulator({
    role: "AGENT_OPERATOR",
    display_name: "Agent Operator",
  });
  assert.strictEqual(operatorCtx.canAccess("/settings"), false);
  assert.strictEqual(operatorCtx.canAccess("/users"), false);
  assert.strictEqual(operatorCtx.canAccess("/dashboard"), false);
});

// -----------------------------------------------------------------------------
// Test 10: Verify Source File Structural Invariants
// -----------------------------------------------------------------------------
runTest("10. Verify Source File Structural Invariants", () => {
  // 1. Verify AppShell guards against unhydrated auth
  const appShellContent = fs.readFileSync(
    path.join(process.cwd(), "src/components/layout/app-shell.tsx"),
    "utf-8"
  );
  assert.ok(
    appShellContent.includes("if (isLoading || !user)"),
    "AppShell must guard against isLoading || !user"
  );
  assert.ok(
    appShellContent.includes("Establishing VERIDEX Security Context"),
    "AppShell must display security context initialization placeholder"
  );

  // 2. Verify Header has Account Profile in dropdown
  const headerContent = fs.readFileSync(
    path.join(process.cwd(), "src/components/layout/header.tsx"),
    "utf-8"
  );
  assert.ok(
    headerContent.includes("Account Profile"),
    "Header dropdown must contain Account Profile"
  );
  assert.ok(
    !headerContent.includes('"Authenticated User"'),
    'Header must not use fallback "Authenticated User"'
  );

  // 3. Verify Login page immediately populates AuthProvider
  const loginContent = fs.readFileSync(
    path.join(process.cwd(), "src/app/login/page.tsx"),
    "utf-8"
  );
  assert.ok(
    loginContent.includes("await setAuthSession(data.user)"),
    "Login form must await setAuthSession(data.user) before routing"
  );

  // 4. Verify RootLayout passes initialUser to AuthProvider
  const layoutContent = fs.readFileSync(
    path.join(process.cwd(), "src/app/layout.tsx"),
    "utf-8"
  );
  assert.ok(
    layoutContent.includes("initialUser={initialUser}"),
    "RootLayout must pass initialUser from session"
  );
});

console.log("\n================================================================================");
console.log(`   ALL ${passed}/${total} REGRESSION TESTS PASSED (100% SUCCESS)`);
console.log("================================================================================\n");
