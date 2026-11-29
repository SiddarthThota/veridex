/**
 * Authoritative Five-Role Permission Configuration for VERIDEX (Phase 9.2).
 *
 * Implements granular navigation visibility, page access control, and functional
 * permission rules across the five canonical roles:
 * - ADMIN
 * - SECURITY_ANALYST
 * - AUDITOR
 * - AGENT_OPERATOR
 * - VIEWER
 *
 * Grounded in the audited v0.8.0 FastAPI backend endpoint permission matrix.
 */

import type { UserRole } from "@/types/auth";

export interface NavItemConfig {
  id: string;
  name: string;
  href: string;
  icon: string;
  description: string;
  allowedRoles: readonly UserRole[];
  category?: "Observability" | "Governance" | "Execution" | "Administration";
}

/**
 * Navigation registry matching Section 2.1 of the Audited Architecture Specification.
 */
export const NAVIGATION_ITEMS: readonly NavItemConfig[] = [
  {
    id: "dashboard",
    name: "Dashboard",
    href: "/dashboard",
    icon: "dashboard",
    description: "Security operations overview & governance analytics",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
    category: "Observability",
  },
  {
    id: "analytics",
    name: "Analytics",
    href: "/analytics",
    icon: "analytics",
    description: "Deep observability, latency percentiles & anomaly monitoring",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
    category: "Observability",
  },
  {
    id: "policies",
    name: "Policies",
    href: "/policies",
    icon: "policies",
    description: "Declarative governance rules, condition trees, and simulations",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
    category: "Governance",
  },
  {
    id: "approvals",
    name: "Approvals",
    href: "/approvals",
    icon: "approvals",
    description: "Human-in-the-loop review queue for gated tool executions",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR"],
    category: "Governance",
  },
  {
    id: "risk",
    name: "Risk Engine",
    href: "/risk",
    icon: "risk",
    description: "Multi-dimensional risk scoring, thresholds, and profiles",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
    category: "Governance",
  },
  {
    id: "agents",
    name: "Agents",
    href: "/agents",
    icon: "agents",
    description: "Registered AI agents, risk tiers, and tool bindings",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
    category: "Execution",
  },
  {
    id: "tools",
    name: "Tools",
    href: "/tools",
    icon: "tools",
    description: "Governed tools, risk classifications, and versions",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR", "VIEWER"],
    category: "Execution",
  },
  {
    id: "runs",
    name: "Agent Runs",
    href: "/runs",
    icon: "runs",
    description: "Agent execution sessions and execution telemetry",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR"],
    category: "Execution",
  },
  {
    id: "forensics",
    name: "Forensics",
    href: "/forensics",
    icon: "forensics",
    description: "Deep execution forensics, tool invocations & telemetry",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR", "AGENT_OPERATOR"],
    category: "Execution",
  },
  {
    id: "audit-logs",
    name: "Audit Logs",
    href: "/audit-logs",
    icon: "audit",
    description: "Unified cryptographic compliance and audit trail",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
    category: "Execution",
  },
  {
    id: "organization",
    name: "Organization",
    href: "/organization",
    icon: "organization",
    description: "Tenant profile and organization settings",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
    category: "Administration",
  },
  {
    id: "users",
    name: "User Management",
    href: "/users",
    icon: "users",
    description: "User directory, role provisioning, and account status",
    allowedRoles: ["ADMIN", "SECURITY_ANALYST", "AUDITOR"],
    category: "Administration",
  },
  {
    id: "settings",
    name: "Settings",
    href: "/settings",
    icon: "settings",
    description: "Platform security policies, cache, and telemetry settings",
    allowedRoles: ["ADMIN"],
    category: "Administration",
  },
] as const;

/**
 * Public routes accessible without authentication.
 */
export const PUBLIC_PATHS: ReadonlySet<string> = new Set([
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/verify-email",
  "/403",
]);

/**
 * Route-to-allowed-roles mapping for page-level access control.
 */
export const ROUTE_PERMISSIONS: Record<string, readonly UserRole[]> = {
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

/**
 * Safely decodes and normalizes URL path segments, resolving traversal (.. and .),
 * stripping query/hash strings, and rejecting malformed or backslash-tainted inputs.
 */
export function normalizePath(rawPath: string | null | undefined): string {
  if (!rawPath || typeof rawPath !== "string") return "";

  let decoded: string;
  try {
    decoded = decodeURIComponent(rawPath);
  } catch {
    return "";
  }

  // Reject backslashes to prevent open-redirect or path delimiter confusion
  if (decoded.includes("\\")) {
    return "";
  }

  // Strip query string and fragments for path resolution
  const pathWithoutQuery = decoded.split(/[?#]/)[0];

  // Resolve path segments (. and .. POSIX normalization)
  const segments = pathWithoutQuery.split("/").filter(Boolean);
  const resolved: string[] = [];

  for (const seg of segments) {
    if (seg === ".") continue;
    if (seg === "..") {
      if (resolved.length > 0) {
        resolved.pop();
      }
    } else {
      resolved.push(seg);
    }
  }

  return "/" + resolved.join("/");
}

/**
 * Check if a role has access to view a specific navigation route.
 */
export function canAccessPage(role: UserRole | undefined, pathname: string): boolean {
  if (!role) return false;

  const normalized = normalizePath(pathname);
  if (!normalized) return false;

  // Root path handling
  if (normalized === "/") {
    return true;
  }

  // Find matching route config
  for (const [routePath, allowed] of Object.entries(ROUTE_PERMISSIONS)) {
    if (routePath !== "/" && (normalized === routePath || normalized.startsWith(`${routePath}/`))) {
      return allowed.includes(role);
    }
  }

  // Unlisted internal routes default to false
  return false;
}

/**
 * Filter navigation items visible to a given user role.
 */
export function getPermittedNavItems(role: UserRole | undefined): readonly NavItemConfig[] {
  if (!role) return [];
  return NAVIGATION_ITEMS.filter((item) => item.allowedRoles.includes(role));
}

/**
 * Determine the safe default landing route after login based on role.
 * Prevents 403 redirect loops for roles blocked from the Analytics Dashboard.
 */
export function getDefaultLandingRoute(role: UserRole | undefined): string {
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

// =========================================================================
// Functional & Mutation Permission Checks (aligned with v0.8.0 API)
// =========================================================================

/** Can view governance analytics endpoints (/api/v1/analytics/*) */
export function canReadAnalytics(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST" || role === "AUDITOR";
}

/** Can decide human approval requests (/api/v1/governance/approvals/{id}/decide) */
export function canDecideApproval(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST";
}

/** Can trigger dry-run policy evaluation (/api/v1/governance/evaluate) */
export function canDryRunEvaluate(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST" || role === "AGENT_OPERATOR";
}

/** Can create or update agent runs and invoke tools (/api/v1/runs/*) */
export function canManageRuns(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "AGENT_OPERATOR";
}

/** Can register, update, and manage agent lifecycles (/api/v1/agents/*) */
export function canManageAgents(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "AGENT_OPERATOR";
}

/** Can register, update, and publish tool definitions (/api/v1/tools/*) */
export function canManageTools(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST";
}

/** Can create, edit, and publish governance policies and rules (/api/v1/policies/*) */
export function canManagePolicies(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST";
}

/** Can create and publish new risk configuration versions (/api/v1/risk/config/versions) */
export function canManageRiskConfig(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST";
}

/** Can simulate policy rules against test invocations (/api/v1/policies/simulate) */
export function canSimulatePolicies(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST" || role === "AUDITOR" || role === "AGENT_OPERATOR";
}

/** Can view organization users list (/api/v1/users) */
export function canReadUsers(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST" || role === "AUDITOR";
}

/** Can reveal unmasked arguments and raw execution outputs in forensics inspection */
export function canRevealSensitiveData(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST";
}

/** Can create, modify, or deactivate user accounts (/api/v1/users) */
export function canManageUsers(role: UserRole | undefined): boolean {
  return role === "ADMIN";
}

/** Can view system audit logs (/api/v1/audit/logs) */
export function canViewAuditLogs(role: UserRole | undefined): boolean {
  return role === "ADMIN" || role === "SECURITY_ANALYST" || role === "AUDITOR";
}

/** Can modify system-wide configuration, cache, and operational settings */
export function canManageSettings(role: UserRole | undefined): boolean {
  return role === "ADMIN";
}



