"use client";

/**
 * Compliance & Audit Trail Workbench (Phase 9.7).
 *
 * Route: /audit-logs
 * Page Access: ADMIN, SECURITY_ANALYST, AUDITOR (AGENT_OPERATOR, VIEWER: Denied HTTP 403)
 *
 * Consolidates cryptographic governance event trails, policy decisions,
 * risk scoring evaluations, and tool execution outcomes for compliance auditing.
 */

import React, { useEffect, useState, useCallback } from "react";
import { AppShell } from "@/components/layout/app-shell";
import { useAuth } from "@/components/auth/auth-context";
import { AuditIcon } from "@/components/ui/icons";

interface AuditLogEntry {
  id: string;
  timestamp: string;
  run_id: string | null;
  agent_id: string | null;
  agent_name: string;
  tool_id: string | null;
  tool_name: string;
  action: string;
  decision: string;
  reason: string | null;
  risk_score: number | null;
  severity: string | null;
  execution_status: string | null;
  execution_duration_ms: number | null;
  violated_rules: Array<{ rule_id?: string; name?: string; description?: string }>;
  approver: string | null;
}

export default function AuditLogsPage() {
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
            Audit Trail Access Control Enforcement
          </p>
          <p className="text-xs text-gray-400 mt-3 leading-relaxed">
            Security audit logs and compliance forensic records are restricted to{" "}
            <span className="font-semibold text-gray-200">ADMIN</span>,{" "}
            <span className="font-semibold text-gray-200">SECURITY_ANALYST</span>, and{" "}
            <span className="font-semibold text-gray-200">AUDITOR</span> roles.
          </p>
        </div>
      </AppShell>
    );
  }

  return <AuthorizedAuditContent />;
}

function AuthorizedAuditContent() {
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [decisionFilter, setDecisionFilter] = useState("ALL");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [selectedEntry, setSelectedEntry] = useState<AuditLogEntry | null>(null);

  const fetchAuditLogs = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (decisionFilter !== "ALL") params.set("decision", decisionFilter);
      if (severityFilter !== "ALL") params.set("severity", severityFilter);
      params.set("limit", "100");

      const res = await fetch(`/api/bff/audit/logs?${params.toString()}`, {
        method: "GET",
        headers: { Accept: "application/json" },
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || data.detail || `Failed with status ${res.status}`);
      }

      const data = await res.json();
      setLogs(data.items || []);
      setTotalCount(data.total || 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error loading audit logs");
    } finally {
      setIsLoading(false);
    }
  }, [search, decisionFilter, severityFilter]);

  useEffect(() => {
    fetchAuditLogs();
  }, [fetchAuditLogs]);

  // Export JSON function
  const handleExportJson = () => {
    const jsonStr = JSON.stringify(logs, null, 2);
    const blob = new Blob([jsonStr], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `veridex-audit-logs-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Severity pill style
  const getSeverityBadge = (severity: string | null) => {
    switch (severity?.toUpperCase()) {
      case "CRITICAL":
        return "bg-rose-500/20 text-rose-300 border-rose-500/30";
      case "HIGH":
        return "bg-orange-500/20 text-orange-300 border-orange-500/30";
      case "MEDIUM":
        return "bg-amber-500/20 text-amber-300 border-amber-500/30";
      case "LOW":
        return "bg-blue-500/20 text-blue-300 border-blue-500/30";
      default:
        return "bg-gray-800 text-gray-400 border-gray-700";
    }
  };

  // Decision pill style
  const getDecisionBadge = (decision: string) => {
    switch (decision?.toUpperCase()) {
      case "ALLOW":
        return "bg-emerald-500/20 text-emerald-300 border-emerald-500/30";
      case "DENY":
        return "bg-rose-500/20 text-rose-300 border-rose-500/30";
      case "REQUIRE_APPROVAL":
        return "bg-amber-500/20 text-amber-300 border-amber-500/30";
      default:
        return "bg-gray-800 text-gray-300 border-gray-700";
    }
  };

  return (
    <AppShell>
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-6 border-b border-gray-800">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
              <AuditIcon className="w-5 h-5" />
            </div>
            <h2 className="text-xl font-bold tracking-tight text-white">Compliance & Audit Trail</h2>
          </div>
          <p className="text-xs text-gray-400 mt-1">
            Immutable cryptographic records of all tool execution requests, policy validations, and governance outcomes.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={fetchAuditLogs}
            disabled={isLoading}
            className="px-3 py-1.5 rounded-lg bg-gray-900 hover:bg-gray-800 border border-gray-700 text-gray-200 text-xs font-medium transition-colors"
          >
            {isLoading ? "Refreshing..." : "↻ Refresh"}
          </button>
          <button
            type="button"
            onClick={handleExportJson}
            disabled={logs.length === 0}
            className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium transition-colors shadow-xs"
          >
            ↓ Export JSON
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl bg-gray-900/60 border border-gray-800/80">
          <span className="text-[11px] font-mono uppercase text-gray-400 block mb-1">Total Audit Records</span>
          <span className="text-2xl font-bold text-white font-mono">{totalCount}</span>
        </div>
        <div className="p-4 rounded-xl bg-gray-900/60 border border-gray-800/80">
          <span className="text-[11px] font-mono uppercase text-gray-400 block mb-1">Denied Invocations</span>
          <span className="text-2xl font-bold text-rose-400 font-mono">
            {logs.filter((l) => l.decision === "DENY").length}
          </span>
        </div>
        <div className="p-4 rounded-xl bg-gray-900/60 border border-gray-800/80">
          <span className="text-[11px] font-mono uppercase text-gray-400 block mb-1">Gated Approvals</span>
          <span className="text-2xl font-bold text-amber-400 font-mono">
            {logs.filter((l) => l.decision === "REQUIRE_APPROVAL").length}
          </span>
        </div>
        <div className="p-4 rounded-xl bg-gray-900/60 border border-gray-800/80">
          <span className="text-[11px] font-mono uppercase text-gray-400 block mb-1">High/Critical Risk Events</span>
          <span className="text-2xl font-bold text-orange-400 font-mono">
            {logs.filter((l) => l.severity === "CRITICAL" || l.severity === "HIGH").length}
          </span>
        </div>
      </div>

      {/* Filter Toolbar */}
      <div className="p-4 rounded-2xl bg-gray-900/60 border border-gray-800/80 flex flex-col md:flex-row gap-3 items-center justify-between">
        <div className="w-full md:w-80">
          <input
            type="text"
            placeholder="Search by agent, tool, or action..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full px-3.5 py-2 bg-gray-950 border border-gray-800 rounded-lg text-xs text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-1 focus:ring-indigo-500"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2 w-full md:w-auto">
          {/* Decision filter */}
          <select
            value={decisionFilter}
            onChange={(e) => setDecisionFilter(e.target.value)}
            className="px-3 py-1.5 bg-gray-950 border border-gray-800 rounded-lg text-xs text-gray-200 focus:outline-hidden focus:ring-1 focus:ring-indigo-500 font-mono"
          >
            <option value="ALL">All Decisions</option>
            <option value="ALLOW">ALLOW</option>
            <option value="DENY">DENY</option>
            <option value="REQUIRE_APPROVAL">REQUIRE_APPROVAL</option>
          </select>

          {/* Severity filter */}
          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="px-3 py-1.5 bg-gray-950 border border-gray-800 rounded-lg text-xs text-gray-200 focus:outline-hidden focus:ring-1 focus:ring-indigo-500 font-mono"
          >
            <option value="ALL">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
        </div>
      </div>

      {/* Error alert */}
      {error && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs">
          {error}
        </div>
      )}

      {/* Audit Log Table */}
      <div className="p-4 rounded-2xl bg-gray-900/60 border border-gray-800/80 overflow-x-auto">
        {isLoading ? (
          <div className="py-20 text-center text-xs text-gray-500">
            <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-2" />
            Loading compliance audit records...
          </div>
        ) : logs.length === 0 ? (
          <div className="py-20 text-center text-xs text-gray-500">
            No audit log entries matching criteria.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-gray-800 text-[11px] font-mono uppercase text-gray-400">
                <th className="py-3 px-3">Timestamp</th>
                <th className="py-3 px-3">Agent</th>
                <th className="py-3 px-3">Tool & Action</th>
                <th className="py-3 px-3">Governance Decision</th>
                <th className="py-3 px-3">Risk Severity</th>
                <th className="py-3 px-3">Execution Outcome</th>
                <th className="py-3 px-3 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800/60 font-mono">
              {logs.map((entry) => (
                <tr key={entry.id} className="hover:bg-gray-800/30 transition-colors">
                  <td className="py-3 px-3 text-gray-400 whitespace-nowrap">
                    {new Date(entry.timestamp).toLocaleString()}
                  </td>
                  <td className="py-3 px-3 font-semibold text-gray-200">
                    {entry.agent_name}
                  </td>
                  <td className="py-3 px-3">
                    <span className="text-indigo-400 font-semibold">{entry.tool_name}</span>
                    <span className="text-gray-500 text-[10px] block font-sans truncate max-w-[180px]">
                      {entry.action}
                    </span>
                  </td>
                  <td className="py-3 px-3">
                    <span
                      className={`inline-block px-2 py-0.5 rounded-md text-[10px] font-semibold border ${getDecisionBadge(
                        entry.decision
                      )}`}
                    >
                      {entry.decision}
                    </span>
                  </td>
                  <td className="py-3 px-3">
                    <span
                      className={`inline-block px-2 py-0.5 rounded-md text-[10px] font-semibold border ${getSeverityBadge(
                        entry.severity
                      )}`}
                    >
                      {entry.severity || "UNKNOWN"}
                    </span>
                  </td>
                  <td className="py-3 px-3 text-gray-300">
                    {entry.execution_status || "PENDING"}
                    {entry.execution_duration_ms !== null && (
                      <span className="text-[10px] text-gray-500 block">
                        {entry.execution_duration_ms} ms
                      </span>
                    )}
                  </td>
                  <td className="py-3 px-3 text-right">
                    <button
                      type="button"
                      onClick={() => setSelectedEntry(entry)}
                      className="px-2 py-1 rounded bg-gray-800 hover:bg-gray-700 text-gray-300 text-[11px] transition-colors"
                    >
                      Inspect
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Event Details Inspection Modal */}
      {selectedEntry && (
        <div
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setSelectedEntry(null)}
        >
          <div
            className="w-full max-w-2xl bg-gray-900 border border-gray-800 rounded-2xl p-6 shadow-2xl space-y-4 max-h-[85vh] overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-gray-800 pb-3">
              <div>
                <h3 className="text-base font-bold text-white">Cryptographic Audit Entry</h3>
                <p className="text-[11px] font-mono text-gray-400 mt-0.5">ID: {selectedEntry.id}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedEntry(null)}
                className="p-1 rounded-lg text-gray-400 hover:text-white hover:bg-gray-800"
              >
                ✕
              </button>
            </div>

            <div className="grid grid-cols-2 gap-4 text-xs font-mono">
              <div className="p-3 bg-gray-950 rounded-xl border border-gray-800">
                <span className="text-gray-500 block mb-1">Timestamp</span>
                <span className="text-gray-200">{new Date(selectedEntry.timestamp).toISOString()}</span>
              </div>
              <div className="p-3 bg-gray-950 rounded-xl border border-gray-800">
                <span className="text-gray-500 block mb-1">Agent Identity</span>
                <span className="text-gray-200">{selectedEntry.agent_name}</span>
              </div>
              <div className="p-3 bg-gray-950 rounded-xl border border-gray-800">
                <span className="text-gray-500 block mb-1">Target Governed Tool</span>
                <span className="text-gray-200">{selectedEntry.tool_name}</span>
              </div>
              <div className="p-3 bg-gray-950 rounded-xl border border-gray-800">
                <span className="text-gray-500 block mb-1">Governance Decision</span>
                <span className={`inline-block px-2 py-0.5 rounded-md border ${getDecisionBadge(selectedEntry.decision)}`}>
                  {selectedEntry.decision}
                </span>
              </div>
            </div>

            {selectedEntry.reason && (
              <div className="p-3 bg-gray-950 rounded-xl border border-gray-800 text-xs">
                <span className="text-gray-500 font-mono block mb-1">Decision Justification</span>
                <p className="text-gray-300 font-sans">{selectedEntry.reason}</p>
              </div>
            )}

            {selectedEntry.violated_rules && selectedEntry.violated_rules.length > 0 && (
              <div className="p-3 bg-rose-500/10 rounded-xl border border-rose-500/20 text-xs">
                <span className="text-rose-300 font-mono font-semibold block mb-2">Violated Policy Rules</span>
                <ul className="space-y-1.5">
                  {selectedEntry.violated_rules.map((rule, idx) => (
                    <li key={idx} className="text-gray-300 font-sans flex items-start gap-2">
                      <span className="text-rose-400 font-mono">•</span>
                      <span>
                        <strong className="text-white font-mono">{rule.name || rule.rule_id}:</strong>{" "}
                        {rule.description || "Policy constraint evaluation failed"}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setSelectedEntry(null)}
                className="px-4 py-2 bg-gray-800 hover:bg-gray-700 text-gray-200 text-xs font-semibold rounded-lg transition-colors"
              >
                Close Inspector
              </button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
