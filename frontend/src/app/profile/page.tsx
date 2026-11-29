"use client";

/**
 * User Profile & Account Settings Screen.
 *
 * Route: /profile
 * Access: All authenticated roles (ADMIN, SECURITY_ANALYST, AUDITOR, AGENT_OPERATOR, VIEWER)
 *
 * Displays actual database-backed user identity, organization affiliation, role badge,
 * account status, and provides permitted display name updates.
 */

import React, { useState, useEffect } from "react";
import { AppShell } from "@/components/layout/app-shell";
import { useAuth } from "@/components/auth/auth-context";
import { RoleBadge } from "@/components/ui/role-badge";

export default function ProfilePage() {
  const { user, organization, refresh } = useAuth();

  const [displayName, setDisplayName] = useState(user?.display_name || "");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    if (user?.display_name) {
      setDisplayName(user.display_name);
    }
  }, [user?.display_name]);

  const handleUpdateProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!displayName.trim()) return;

    setSaving(true);
    setMessage(null);

    try {
      const res = await fetch("/api/auth/profile", {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
        body: JSON.stringify({ display_name: displayName.trim() }),
      });

      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        setMessage({ type: "error", text: data.error || "Failed to update profile." });
      } else {
        setMessage({ type: "success", text: "Profile updated successfully." });
        await refresh();
      }
    } catch {
      setMessage({ type: "error", text: "Network error. Please try again." });
    } finally {
      setSaving(false);
    }
  };

  const userInitial = (user?.display_name || user?.email || "U")[0].toUpperCase();

  return (
    <AppShell>
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Header */}
        <div className="pb-5 border-b border-gray-800">
          <h1 className="text-xl font-bold tracking-tight text-white">Account Profile</h1>
          <p className="text-xs text-gray-400 mt-1">
            Manage your personal identity and review your organization credentials.
          </p>
        </div>

        {/* Identity Overview Card */}
        <div className="p-6 bg-gray-900/80 border border-gray-800 rounded-2xl shadow-xl flex flex-col sm:flex-row items-start sm:items-center gap-5">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-white text-xl font-bold shadow-lg shadow-indigo-500/20">
            {userInitial}
          </div>
          <div className="space-y-1">
            <div className="flex items-center gap-3">
              <h2 className="text-lg font-bold text-white tracking-tight">
                {user?.display_name || user?.email || "Account Profile"}
              </h2>
              {user?.role && <RoleBadge role={user.role} size="sm" />}
            </div>
            <p className="text-xs text-gray-400 font-mono">{user?.email}</p>
            <div className="flex items-center gap-2 pt-1 text-[11px] text-gray-500">
              <span>Account Status:</span>
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                {user?.status ? user.status.toUpperCase() : "ACTIVE"}
              </span>
              <span className="text-gray-600">•</span>
              <span>Email:</span>
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                {user?.is_verified ? "Verified" : "Pending Verification"}
              </span>
            </div>
          </div>
        </div>

        {/* Form and Organization Details */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Editable Profile Attributes */}
          <div className="p-6 bg-gray-900/60 border border-gray-800 rounded-2xl space-y-4">
            <h3 className="text-sm font-semibold text-white">Personal Information</h3>
            <p className="text-xs text-gray-400 leading-relaxed">
              Update your display name visible across governance decisions, audit records, and tool runs.
            </p>

            {message && (
              <div
                className={`p-3 rounded-xl text-xs font-medium border ${
                  message.type === "success"
                    ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-300"
                    : "bg-rose-500/10 border-rose-500/20 text-rose-300"
                }`}
              >
                {message.text}
              </div>
            )}

            <form onSubmit={handleUpdateProfile} className="space-y-4 pt-2">
              <div>
                <label className="block text-xs font-semibold text-gray-300 mb-1.5">
                  Display Name
                </label>
                <input
                  type="text"
                  required
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Full Name"
                  className="w-full px-3.5 py-2.5 text-xs bg-gray-950 border border-gray-800 rounded-xl text-white placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-gray-300 mb-1.5">
                  Email Address <span className="text-gray-500 font-normal">(Primary Identifier)</span>
                </label>
                <input
                  type="email"
                  disabled
                  value={user?.email || ""}
                  className="w-full px-3.5 py-2.5 text-xs bg-gray-950/40 border border-gray-800/60 rounded-xl text-gray-400 font-mono cursor-not-allowed"
                />
                <p className="text-[10px] text-gray-500 mt-1">
                  Email modifications require administrative contact.
                </p>
              </div>

              <button
                type="submit"
                disabled={saving || !displayName.trim()}
                className="py-2.5 px-5 text-xs font-semibold rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white transition-colors shadow-md disabled:opacity-50"
              >
                {saving ? "Saving Changes..." : "Save Profile"}
              </button>
            </form>
          </div>

          {/* Organization Affiliation */}
          <div className="p-6 bg-gray-900/60 border border-gray-800 rounded-2xl space-y-4">
            <h3 className="text-sm font-semibold text-white">Organization Affiliation</h3>
            <p className="text-xs text-gray-400 leading-relaxed">
              Your account is cryptographically scoped to this tenant organization. Cross-tenant access is strictly barred.
            </p>

            <div className="space-y-3 pt-2 text-xs">
              <div className="p-3 bg-gray-950/80 rounded-xl border border-gray-800">
                <span className="text-gray-500 text-[11px] block">Tenant Name</span>
                <span className="text-gray-200 font-semibold text-sm">
                  {organization?.name || user?.organization_name || "Primary Organization"}
                </span>
              </div>

              <div className="p-3 bg-gray-950/80 rounded-xl border border-gray-800">
                <span className="text-gray-500 text-[11px] block">Tenant Organization ID</span>
                <span className="text-indigo-400 font-mono text-[11px] break-all">
                  {user?.organization_id || "Unresolved"}
                </span>
              </div>

              <div className="p-3 bg-gray-950/80 rounded-xl border border-gray-800">
                <span className="text-gray-500 text-[11px] block">Assigned RBAC Role</span>
                <div className="mt-1">
                  {user?.role && <RoleBadge role={user.role} size="md" />}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
