"use client";

/**
 * User Management & Access Control Workbench.
 *
 * Route: /users
 * Page Access: ADMIN, SECURITY_ANALYST, AUDITOR (AGENT_OPERATOR, VIEWER: Denied HTTP 403)
 * Mutation Access: ADMIN (canManageUsers)
 *
 * Implements user directory discovery, account provisioning, invitation dispatch,
 * role adjustments, session revocations, and account status management across canonical roles.
 */

import React, { useEffect, useState, useCallback } from "react";
import { AppShell } from "@/components/layout/app-shell";
import { useAuth } from "@/components/auth/auth-context";
import { canManageUsers } from "@/lib/permissions";
import { RoleBadge } from "@/components/ui/role-badge";
import { UsersIcon } from "@/components/ui/icons";
import type { UserRole } from "@/types/auth";

interface UserRecord {
  id: string;
  email: string;
  display_name: string | null;
  role: UserRole;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

interface InvitationRecord {
  id: string;
  organization_id: string;
  email: string;
  role: UserRole;
  status: "PENDING" | "ACCEPTED" | "REVOKED" | "EXPIRED";
  invited_by_id: string;
  created_at: string;
  expires_at: string;
}

const CANONICAL_ROLES: UserRole[] = [
  "ADMIN",
  "SECURITY_ANALYST",
  "AUDITOR",
  "AGENT_OPERATOR",
  "VIEWER",
];

export default function UserManagementPage() {
  const { user } = useAuth();
  const isUnauthorized = user?.role === "VIEWER" || user?.role === "AGENT_OPERATOR";

  if (isUnauthorized) {
    return (
      <AppShell>
        <div className="flex flex-col items-center justify-center p-12 text-center my-12 max-w-xl mx-auto rounded-3xl bg-gray-900/60 border border-rose-500/20 shadow-2xl backdrop-blur-md">
          <div className="w-16 h-16 rounded-2xl bg-rose-500/10 text-rose-400 border border-rose-500/20 flex items-center justify-center mb-4">
            <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"
              />
            </svg>
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">Access Restricted</h2>
          <p className="text-xs text-rose-300 font-medium mt-1">
            User Management Directory Control
          </p>
          <p className="text-xs text-gray-400 mt-3 leading-relaxed">
            The user directory and access administration workbench is restricted to{" "}
            <span className="font-semibold text-gray-200">ADMIN</span>,{" "}
            <span className="font-semibold text-gray-200">SECURITY_ANALYST</span>, and{" "}
            <span className="font-semibold text-gray-200">AUDITOR</span> roles.
          </p>
        </div>
      </AppShell>
    );
  }

  return <AuthorizedUserManagementContent />;
}

function AuthorizedUserManagementContent() {
  const { user: currentUser } = useAuth();
  const isAdmin = canManageUsers(currentUser?.role);

  const [users, setUsers] = useState<UserRecord[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<string>("ALL");

  // Modals
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [isInviteModalOpen, setIsInviteModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<UserRecord | null>(null);

  // Create Form State
  const [createEmail, setCreateEmail] = useState("");
  const [createDisplayName, setCreateDisplayName] = useState("");
  const [createPassword, setCreatePassword] = useState("");
  const [createRole, setCreateRole] = useState<UserRole>("VIEWER");
  const [isCreating, setIsCreating] = useState(false);

  // Invite Form State
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<UserRole>("VIEWER");
  const [isInviting, setIsInviting] = useState(false);
  const [inviteResult, setInviteResult] = useState<{ token: string; url: string } | null>(null);

  // Invitations Directory State
  const [invitations, setInvitations] = useState<InvitationRecord[]>([]);
  const [isLoadingInvitations, setIsLoadingInvitations] = useState(false);
  const [actioningInviteId, setActioningInviteId] = useState<string | null>(null);
  const [invitationStatusFilter, setInvitationStatusFilter] = useState<string>("ALL");

  // Edit Form State
  const [editRole, setEditRole] = useState<UserRole>("VIEWER");
  const [editIsActive, setEditIsActive] = useState(true);
  const [isUpdating, setIsUpdating] = useState(false);
  const [revokingId, setRevokingId] = useState<string | null>(null);

  const fetchUsers = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (roleFilter !== "ALL") params.set("role", roleFilter);
      params.set("limit", "100");

      const res = await fetch(`/api/bff/users?${params.toString()}`, {
        method: "GET",
        headers: { Accept: "application/json" },
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || data.detail || `Failed to fetch users (${res.status})`);
      }

      const data = await res.json();
      const rawList = Array.isArray(data) ? data : (data.items || []);
      const normalizedUsers: UserRecord[] = rawList.map((u: {
        id: string;
        email: string;
        display_name: string | null;
        role: UserRole;
        status?: string;
        is_active?: boolean;
        is_verified?: boolean;
        created_at?: string;
      }) => ({
        id: u.id,
        email: u.email,
        display_name: u.display_name,
        role: u.role,
        is_active: u.status === "ACTIVE" || u.is_active === true,
        is_verified: u.is_verified ?? true,
        created_at: u.created_at || new Date().toISOString(),
      }));

      setUsers(normalizedUsers);
      setTotalCount(normalizedUsers.length);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error loading users");
    } finally {
      setIsLoading(false);
    }
  }, [search, roleFilter]);

  const fetchInvitations = useCallback(async () => {
    if (!isAdmin) return;
    setIsLoadingInvitations(true);
    try {
      const params = new URLSearchParams();
      if (invitationStatusFilter !== "ALL") {
        params.set("status", invitationStatusFilter);
      }
      const res = await fetch(`/api/bff/users/invitations?${params.toString()}`, {
        method: "GET",
        headers: { Accept: "application/json" },
      });
      if (!res.ok) {
        return;
      }
      const data = await res.json();
      setInvitations(data.items || []);
    } catch {
      // safe fallback
    } finally {
      setIsLoadingInvitations(false);
    }
  }, [isAdmin, invitationStatusFilter]);

  const handleRevokeInvitation = async (invitationId: string) => {
    setActioningInviteId(invitationId);
    setError(null);
    try {
      const res = await fetch(`/api/bff/users/invitations/${invitationId}`, {
        method: "DELETE",
        headers: {
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.error || data.detail || "Failed to revoke invitation");
      }
      setSuccessMessage("Invitation revoked successfully.");
      setTimeout(() => setSuccessMessage(null), 4000);
      fetchInvitations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke invitation");
    } finally {
      setActioningInviteId(null);
    }
  };

  const handleResendInvitation = async (invitationId: string) => {
    setActioningInviteId(invitationId);
    setError(null);
    try {
      const res = await fetch(`/api/bff/users/invitations/${invitationId}/resend`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.error || data.detail || "Failed to resend invitation");
      }
      const freshUrl = `${window.location.origin}/register?invite=${data.invitation_token}&email=${encodeURIComponent(data.email)}`;
      navigator.clipboard.writeText(freshUrl).catch(() => {});
      setSuccessMessage(`Invitation resent to ${data.email}. Fresh registration link copied to clipboard.`);
      setTimeout(() => setSuccessMessage(null), 5000);
      fetchInvitations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resend invitation");
    } finally {
      setActioningInviteId(null);
    }
  };

  useEffect(() => {
    fetchUsers();
    fetchInvitations();
  }, [fetchUsers, fetchInvitations]);

  // Handle Create User
  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsCreating(true);
    setError(null);
    try {
      const res = await fetch("/api/bff/users", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
        body: JSON.stringify({
          email: createEmail.trim(),
          display_name: createDisplayName.trim() || undefined,
          password: createPassword,
          role: createRole,
        }),
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || data.detail || `Failed to create user (${res.status})`);
      }

      setIsCreateModalOpen(false);
      setCreateEmail("");
      setCreateDisplayName("");
      setCreatePassword("");
      setCreateRole("VIEWER");
      setSuccessMessage("User account provisioned successfully.");
      setTimeout(() => setSuccessMessage(null), 4000);
      fetchUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create user");
    } finally {
      setIsCreating(false);
    }
  };

  // Handle Invite User
  const handleInviteUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsInviting(true);
    setError(null);
    setInviteResult(null);

    try {
      const res = await fetch("/api/bff/users/invite", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
        body: JSON.stringify({
          email: inviteEmail.trim(),
          role: inviteRole,
        }),
      });

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.error || data.detail || `Failed to dispatch invitation (${res.status})`);
      }

      setInviteResult({
        token: data.invitation_token,
        url: `${window.location.origin}/register?invite=${data.invitation_token}&email=${encodeURIComponent(inviteEmail.trim())}`,
      });
      setSuccessMessage(`Invitation dispatched to ${inviteEmail.trim()}.`);
      setTimeout(() => setSuccessMessage(null), 4000);
      fetchInvitations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to invite user");
    } finally {
      setIsInviting(false);
    }
  };

  // Revoke User Sessions
  const handleRevokeSessions = async (userId: string) => {
    setRevokingId(userId);
    setError(null);
    try {
      const res = await fetch(`/api/bff/users/${userId}/revoke-sessions`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
      });

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.error || data.detail || `Failed to revoke sessions (${res.status})`);
      }

      setSuccessMessage("All active sessions revoked for user.");
      setTimeout(() => setSuccessMessage(null), 4000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke sessions");
    } finally {
      setRevokingId(null);
    }
  };

  // Open Edit Modal
  const openEditModal = (u: UserRecord) => {
    setEditingUser(u);
    setEditRole(u.role);
    setEditIsActive(u.is_active);
  };

  // Handle Update User
  const handleUpdateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingUser) return;
    setIsUpdating(true);
    setError(null);

    try {
      const res = await fetch(`/api/bff/users/${editingUser.id}`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
        body: JSON.stringify({
          role: editRole,
          status: editIsActive ? "ACTIVE" : "INACTIVE",
        }),
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || data.detail || `Failed to update user (${res.status})`);
      }

      setEditingUser(null);
      setSuccessMessage("User account updated successfully.");
      setTimeout(() => setSuccessMessage(null), 4000);
      fetchUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update user");
    } finally {
      setIsUpdating(false);
    }
  };

  return (
    <AppShell>
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-6 border-b border-gray-800">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
              <UsersIcon className="w-5 h-5" />
            </div>
            <h2 className="text-xl font-bold tracking-tight text-white">User Management</h2>
          </div>
          <p className="text-xs text-gray-400 mt-1">
            Enterprise role-based access control, invitations, and authorized identity directory.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={fetchUsers}
            disabled={isLoading}
            className="px-3 py-1.5 rounded-lg bg-gray-900 hover:bg-gray-800 border border-gray-700 text-gray-200 text-xs font-medium transition-colors"
          >
            {isLoading ? "Refreshing..." : "↻ Refresh"}
          </button>
          {isAdmin && (
            <>
              <button
                type="button"
                onClick={() => {
                  setInviteResult(null);
                  setInviteEmail("");
                  setIsInviteModalOpen(true);
                }}
                className="px-3 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 border border-gray-700 text-gray-200 text-xs font-medium transition-colors flex items-center gap-1.5"
              >
                <span>✉ Invite User</span>
              </button>
              <button
                type="button"
                onClick={() => setIsCreateModalOpen(true)}
                className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium transition-colors shadow-xs flex items-center gap-1.5"
              >
                <span>+ Add User</span>
              </button>
            </>
          )}
        </div>
      </div>

      {/* Notifications */}
      {successMessage && (
        <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center justify-between">
          <span>✓ {successMessage}</span>
          <button type="button" onClick={() => setSuccessMessage(null)} className="text-gray-400 hover:text-white">✕</button>
        </div>
      )}
      {error && (
        <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center justify-between">
          <span>⚠️ {error}</span>
          <button type="button" onClick={() => setError(null)} className="text-gray-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Filter Bar */}
      <div className="p-4 rounded-2xl bg-gray-900/60 border border-gray-800/80 flex flex-col md:flex-row gap-3 items-center justify-between">
        <div className="w-full md:w-80">
          <input
            type="text"
            placeholder="Search users by name or email..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full px-3.5 py-2 bg-gray-950 border border-gray-800 rounded-lg text-xs text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-1 focus:ring-indigo-500"
          />
        </div>

        <div className="flex items-center gap-2 w-full md:w-auto">
          <select
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            className="px-3 py-1.5 bg-gray-950 border border-gray-800 rounded-lg text-xs text-gray-200 focus:outline-hidden focus:ring-1 focus:ring-indigo-500 font-mono"
          >
            <option value="ALL">All Roles ({totalCount})</option>
            {CANONICAL_ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* User Roster Table */}
      <div className="p-4 rounded-2xl bg-gray-900/60 border border-gray-800/80 overflow-x-auto">
        {isLoading ? (
          <div className="py-16 text-center text-xs text-gray-500">
            <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-2" />
            Loading user directory...
          </div>
        ) : users.length === 0 ? (
          <div className="py-16 text-center text-xs text-gray-500">
            No users found matching query.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-gray-800 text-[11px] font-mono uppercase text-gray-400">
                <th className="py-3 px-3">User</th>
                <th className="py-3 px-3">Role</th>
                <th className="py-3 px-3">Account Status</th>
                <th className="py-3 px-3">Email Verified</th>
                {isAdmin && <th className="py-3 px-3 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800/60">
              {users.map((u) => {
                const isSelf = currentUser?.id === u.id;
                return (
                  <tr key={u.id} className="hover:bg-gray-800/30 transition-colors">
                    <td className="py-3 px-3">
                      <div className="flex items-center gap-2.5">
                        <div className="w-7 h-7 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-white text-[11px] font-semibold">
                          {(u.display_name?.charAt(0) || u.email.charAt(0)).toUpperCase()}
                        </div>
                        <div>
                          <span className="font-semibold text-gray-200 block">
                            {u.display_name || "Unnamed User"}
                            {isSelf && (
                              <span className="ml-1.5 px-1.5 py-0.2 rounded-sm text-[10px] bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 font-mono">
                                YOU
                              </span>
                            )}
                          </span>
                          <span className="text-gray-400 font-mono text-[11px] block">{u.email}</span>
                        </div>
                      </div>
                    </td>
                    <td className="py-3 px-3">
                      <RoleBadge role={u.role} size="sm" />
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-mono border ${
                          u.is_active
                            ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
                            : "bg-gray-800 text-gray-400 border-gray-700"
                        }`}
                      >
                        <span className={`w-1.5 h-1.5 rounded-full ${u.is_active ? "bg-emerald-500" : "bg-gray-500"}`} />
                        {u.is_active ? "ACTIVE" : "SUSPENDED"}
                      </span>
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-mono border ${
                          u.is_verified
                            ? "bg-indigo-500/10 text-indigo-400 border-indigo-500/20"
                            : "bg-amber-500/10 text-amber-400 border-amber-500/20"
                        }`}
                      >
                        {u.is_verified ? "Verified" : "Pending"}
                      </span>
                    </td>
                    {isAdmin && (
                      <td className="py-3 px-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => openEditModal(u)}
                            className="px-2.5 py-1 rounded bg-gray-800 hover:bg-gray-700 text-gray-300 text-xs font-medium transition-colors"
                          >
                            Edit
                          </button>
                          {!isSelf && (
                            <button
                              type="button"
                              onClick={() => handleRevokeSessions(u.id)}
                              disabled={revokingId === u.id}
                              className="px-2.5 py-1 rounded bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/30 text-xs font-medium transition-colors disabled:opacity-50"
                              title="Terminate all active refresh tokens and user sessions"
                            >
                              {revokingId === u.id ? "Revoking..." : "Revoke Sessions"}
                            </button>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Pending & Historical Invitations Section (ADMIN only) */}
      {isAdmin && (
        <div className="p-4 rounded-2xl bg-gray-900/60 border border-gray-800/80 space-y-4">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 border-b border-gray-800 pb-3">
            <div className="flex items-center gap-2.5">
              <span className="text-base font-bold text-white tracking-tight">Organization Invitations</span>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                {invitations.length} total
              </span>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={invitationStatusFilter}
                onChange={(e) => setInvitationStatusFilter(e.target.value)}
                className="px-2.5 py-1.5 bg-gray-950 border border-gray-800 rounded-lg text-xs text-gray-200 focus:outline-hidden focus:ring-1 focus:ring-indigo-500 font-mono"
              >
                <option value="ALL">All Statuses</option>
                <option value="PENDING">Pending</option>
                <option value="ACCEPTED">Accepted</option>
                <option value="REVOKED">Revoked</option>
                <option value="EXPIRED">Expired</option>
              </select>
              <button
                type="button"
                onClick={fetchInvitations}
                disabled={isLoadingInvitations}
                className="px-2.5 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-200 text-xs font-medium"
              >
                {isLoadingInvitations ? "..." : "↻ Refresh"}
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            {isLoadingInvitations ? (
              <div className="py-8 text-center text-xs text-gray-500">Loading invitations...</div>
            ) : invitations.length === 0 ? (
              <div className="py-8 text-center text-xs text-gray-500">
                No organization invitations found. Click &quot;Invite User&quot; above to invite colleagues.
              </div>
            ) : (
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-gray-800 text-[11px] font-semibold text-gray-400 uppercase tracking-wider font-mono">
                    <th className="py-3 px-3">Recipient Email</th>
                    <th className="py-3 px-3">Role</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 px-3">Created</th>
                    <th className="py-3 px-3">Expires</th>
                    <th className="py-3 px-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800/50">
                  {invitations.map((inv) => {
                    const isPending = inv.status === "PENDING";
                    const isExpired = inv.status === "EXPIRED";
                    const statusBadgeClass =
                      inv.status === "ACCEPTED"
                        ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/30"
                        : inv.status === "PENDING"
                        ? "bg-amber-500/10 text-amber-300 border-amber-500/30"
                        : inv.status === "REVOKED"
                        ? "bg-rose-500/10 text-rose-300 border-rose-500/30"
                        : "bg-gray-800 text-gray-400 border-gray-700";

                    return (
                      <tr key={inv.id} className="hover:bg-gray-800/20 transition-colors">
                        <td className="py-3 px-3 font-mono font-medium text-gray-200">
                          {inv.email}
                        </td>
                        <td className="py-3 px-3">
                          <RoleBadge role={inv.role} />
                        </td>
                        <td className="py-3 px-3">
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono border ${statusBadgeClass}`}>
                            {inv.status}
                          </span>
                        </td>
                        <td className="py-3 px-3 text-gray-400 font-mono text-[11px]">
                          {new Date(inv.created_at).toLocaleDateString()}
                        </td>
                        <td className="py-3 px-3 text-gray-400 font-mono text-[11px]">
                          {new Date(inv.expires_at).toLocaleDateString()}
                        </td>
                        <td className="py-3 px-3 text-right">
                          <div className="flex items-center justify-end gap-1.5">
                            {(isPending || isExpired) && (
                              <button
                                type="button"
                                onClick={() => handleResendInvitation(inv.id)}
                                disabled={actioningInviteId === inv.id}
                                className="px-2 py-1 rounded bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 text-[11px] font-medium transition-colors disabled:opacity-50"
                                title="Rotate token, extend expiration, and re-dispatch invitation"
                              >
                                {actioningInviteId === inv.id ? "Sending..." : "Resend"}
                              </button>
                            )}
                            {isPending && (
                              <button
                                type="button"
                                onClick={() => handleRevokeInvitation(inv.id)}
                                disabled={actioningInviteId === inv.id}
                                className="px-2 py-1 rounded bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/30 text-[11px] font-medium transition-colors disabled:opacity-50"
                                title="Revoke this invitation token"
                              >
                                {actioningInviteId === inv.id ? "Revoking..." : "Revoke"}
                              </button>
                            )}
                            {!isPending && !isExpired && (
                              <span className="text-gray-600 text-xs px-2">—</span>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {/* Invite User Modal */}
      {isInviteModalOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setIsInviteModalOpen(false)}
        >
          <div
            className="w-full max-w-md bg-gray-900 border border-gray-800 rounded-2xl p-6 shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-gray-800 pb-3">
              <h3 className="text-base font-bold text-white">Invite Team Member</h3>
              <button
                type="button"
                onClick={() => setIsInviteModalOpen(false)}
                className="p-1 rounded-lg text-gray-400 hover:text-white"
              >
                ✕
              </button>
            </div>

            {inviteResult ? (
              <div className="space-y-4">
                <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs">
                  <p className="font-semibold mb-1">Invitation Token Dispatched</p>
                  <p className="font-mono text-[11px] break-all text-gray-300">{inviteResult.url}</p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard.writeText(inviteResult.url);
                    setSuccessMessage("Invitation link copied to clipboard!");
                    setTimeout(() => setSuccessMessage(null), 3000);
                  }}
                  className="w-full py-2 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold"
                >
                  Copy Invitation Link
                </button>
              </div>
            ) : (
              <form onSubmit={handleInviteUser} className="space-y-3.5 text-xs">
                <div>
                  <label className="block text-gray-300 font-medium mb-1">Invitee Email</label>
                  <input
                    type="email"
                    required
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="analyst@company.com"
                    className="w-full px-3 py-2 bg-gray-950 border border-gray-800 rounded-lg text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-1 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-gray-300 font-medium mb-1">Assigned Role</label>
                  <select
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value as UserRole)}
                    className="w-full px-3 py-2 bg-gray-950 border border-gray-800 rounded-lg text-gray-200 focus:outline-hidden focus:ring-1 focus:ring-indigo-500 font-mono"
                  >
                    {CANONICAL_ROLES.map((r) => (
                      <option key={r} value={r}>
                        {r}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex justify-end gap-2 pt-3 border-t border-gray-800">
                  <button
                    type="button"
                    onClick={() => setIsInviteModalOpen(false)}
                    className="px-3 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-300"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isInviting}
                    className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-medium disabled:opacity-50"
                  >
                    {isInviting ? "Dispatching..." : "Send Invitation"}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* Create User Modal */}
      {isCreateModalOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setIsCreateModalOpen(false)}
        >
          <div
            className="w-full max-w-md bg-gray-900 border border-gray-800 rounded-2xl p-6 shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-gray-800 pb-3">
              <h3 className="text-base font-bold text-white">Provision New User</h3>
              <button
                type="button"
                onClick={() => setIsCreateModalOpen(false)}
                className="p-1 rounded-lg text-gray-400 hover:text-white"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateUser} className="space-y-3.5 text-xs">
              <div>
                <label className="block text-gray-300 font-medium mb-1">Work Email</label>
                <input
                  type="email"
                  required
                  value={createEmail}
                  onChange={(e) => setCreateEmail(e.target.value)}
                  placeholder="analyst@veridex.internal"
                  className="w-full px-3 py-2 bg-gray-950 border border-gray-800 rounded-lg text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-1 focus:ring-indigo-500"
                />
              </div>

              <div>
                <label className="block text-gray-300 font-medium mb-1">Full Display Name</label>
                <input
                  type="text"
                  value={createDisplayName}
                  onChange={(e) => setCreateDisplayName(e.target.value)}
                  placeholder="Jane Analyst"
                  className="w-full px-3 py-2 bg-gray-950 border border-gray-800 rounded-lg text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-1 focus:ring-indigo-500"
                />
              </div>

              <div>
                <label className="block text-gray-300 font-medium mb-1">Temporary Password</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={createPassword}
                  onChange={(e) => setCreatePassword(e.target.value)}
                  placeholder="Min 8 characters"
                  className="w-full px-3 py-2 bg-gray-950 border border-gray-800 rounded-lg text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-1 focus:ring-indigo-500"
                />
              </div>

              <div>
                <label className="block text-gray-300 font-medium mb-1">Assigned Role</label>
                <select
                  value={createRole}
                  onChange={(e) => setCreateRole(e.target.value as UserRole)}
                  className="w-full px-3 py-2 bg-gray-950 border border-gray-800 rounded-lg text-gray-200 focus:outline-hidden focus:ring-1 focus:ring-indigo-500 font-mono"
                >
                  {CANONICAL_ROLES.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex justify-end gap-2 pt-3 border-t border-gray-800">
                <button
                  type="button"
                  onClick={() => setIsCreateModalOpen(false)}
                  className="px-3 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isCreating}
                  className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-medium disabled:opacity-50"
                >
                  {isCreating ? "Provisioning..." : "Create Account"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit User Modal */}
      {editingUser && (
        <div
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setEditingUser(null)}
        >
          <div
            className="w-full max-w-md bg-gray-900 border border-gray-800 rounded-2xl p-6 shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-gray-800 pb-3">
              <div>
                <h3 className="text-base font-bold text-white">Adjust Account Settings</h3>
                <p className="text-[11px] font-mono text-gray-400 mt-0.5">{editingUser.email}</p>
              </div>
              <button
                type="button"
                onClick={() => setEditingUser(null)}
                className="p-1 rounded-lg text-gray-400 hover:text-white"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleUpdateUser} className="space-y-4 text-xs">
              <div>
                <label className="block text-gray-300 font-medium mb-1">Assigned Canonical Role</label>
                <select
                  value={editRole}
                  disabled={currentUser?.id === editingUser.id}
                  onChange={(e) => setEditRole(e.target.value as UserRole)}
                  className="w-full px-3 py-2 bg-gray-950 border border-gray-800 rounded-lg text-gray-200 focus:outline-hidden focus:ring-1 focus:ring-indigo-500 font-mono disabled:opacity-50"
                >
                  {CANONICAL_ROLES.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
                {currentUser?.id === editingUser.id && (
                  <p className="text-[10px] text-amber-400 mt-1 font-mono">
                    Self-demotion disabled: You cannot alter your own admin role.
                  </p>
                )}
              </div>

              <div>
                <label className="flex items-center gap-2 cursor-pointer text-gray-300 select-none">
                  <input
                    type="checkbox"
                    checked={editIsActive}
                    disabled={currentUser?.id === editingUser.id}
                    onChange={(e) => setEditIsActive(e.target.checked)}
                    className="w-4 h-4 rounded-sm bg-gray-950 border-gray-800 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span>Account Active (Permit Login)</span>
                </label>
                {currentUser?.id === editingUser.id && (
                  <p className="text-[10px] text-amber-400 mt-1 font-mono">
                    Self-deactivation disabled: You cannot suspend your own admin account.
                  </p>
                )}
              </div>

              <div className="flex justify-end gap-2 pt-3 border-t border-gray-800">
                <button
                  type="button"
                  onClick={() => setEditingUser(null)}
                  className="px-3 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isUpdating}
                  className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-medium disabled:opacity-50"
                >
                  {isUpdating ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AppShell>
  );
}
