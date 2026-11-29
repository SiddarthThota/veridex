"use client";

/**
 * Dedicated Execution Forensics Workbench (Phase 9.7).
 *
 * Route: /forensics
 * Page Access: ADMIN, SECURITY_ANALYST, AUDITOR, AGENT_OPERATOR (VIEWER: Denied HTTP 403)
 * Action Access: ADMIN, SECURITY_ANALYST (canRevealSensitiveData)
 *
 * Provides cross-run deep forensic inspection of agent execution sessions,
 * tool invocation timelines, argument masking, and role-authorized plaintext reveals.
 */

import React, { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { AppShell } from "@/components/layout/app-shell";
import { useAuth } from "@/components/auth/auth-context";
import { canRevealSensitiveData } from "@/lib/permissions";
import { fetchRuns, fetchRunInvocations, RunApiError } from "@/lib/runs/runs-api";
import type { AgentRunResponse, ToolRequestResponse } from "@/types/runs";
import { RunStatusBadge } from "@/components/runs/run-status-badge";
import { InvocationTimeline } from "@/components/runs/invocation-timeline";
import { InvocationDetailDrawer } from "@/components/runs/invocation-detail-drawer";
import { formatDate } from "@/lib/runs/runs-formatters";
import { ForensicsIcon } from "@/components/ui/icons";

export default function ForensicsWorkbenchPage() {
  const { user } = useAuth();
  const isViewer = user?.role === "VIEWER";

  // If VIEWER, block immediately with canonical boundary enforcement
  if (isViewer) {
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
            Execution Forensics Boundary Enforcement
          </p>
          <p className="text-xs text-gray-400 mt-3 leading-relaxed">
            In accordance with VERIDEX governance architecture and the backend security matrix, the{" "}
            <span className="font-semibold text-gray-200">VIEWER</span> role is strictly denied access
            to execution sessions, tool invocation timelines, and forensic telemetry.
          </p>
        </div>
      </AppShell>
    );
  }

  return <AuthorizedForensicsContent />;
}

function AuthorizedForensicsContent() {
  const { user } = useAuth();
  const canReveal = canRevealSensitiveData(user?.role);

  const [runs, setRuns] = useState<AgentRunResponse[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>("");
  const [invocations, setInvocations] = useState<ToolRequestResponse[]>([]);
  const [selectedInvocation, setSelectedInvocation] = useState<ToolRequestResponse | null>(null);
  const [isLoadingRuns, setIsLoadingRuns] = useState(true);
  const [isLoadingInvocations, setIsLoadingInvocations] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchFilter, setSearchFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");

  // Load available runs
  useEffect(() => {
    let mounted = true;

    async function loadRuns() {
      setIsLoadingRuns(true);
      setError(null);
      try {
        const response = await fetchRuns({ limit: 50 });
        if (!mounted) return;
        setRuns(response.items);
        if (response.items.length > 0) {
          setSelectedRunId(response.items[0].id);
        }
      } catch (err) {
        if (!mounted) return;
        const msg = err instanceof RunApiError ? err.detail : "Failed to load execution runs";
        setError(msg);
      } finally {
        if (mounted) setIsLoadingRuns(false);
      }
    }

    loadRuns();
    return () => {
      mounted = false;
    };
  }, []);

  // Load invocations for the selected run
  const loadInvocations = useCallback(async (runId: string) => {
    if (!runId) {
      setInvocations([]);
      return;
    }
    setIsLoadingInvocations(true);
    try {
      const response = await fetchRunInvocations(runId, 100);
      setInvocations(response.items);
    } catch (err) {
      const msg = err instanceof RunApiError ? err.detail : "Failed to load invocations";
      setError(msg);
    } finally {
      setIsLoadingInvocations(false);
    }
  }, []);

  useEffect(() => {
    if (selectedRunId) {
      loadInvocations(selectedRunId);
    }
  }, [selectedRunId, loadInvocations]);

  const activeRun = runs.find((r) => r.id === selectedRunId);

  // Filter invocations
  const filteredInvocations = invocations.filter((inv) => {
    if (statusFilter !== "ALL") {
      const execStatus = inv.execution?.status || "PENDING";
      if (execStatus !== statusFilter) return false;
    }
    if (searchFilter.trim()) {
      const q = searchFilter.toLowerCase();
      const toolMatch = inv.tool_id?.toLowerCase().includes(q);
      const decisionMatch = inv.decision?.toLowerCase().includes(q);
      const idMatch = inv.id?.toLowerCase().includes(q);
      const argsMatch = JSON.stringify(inv.arguments || {}).toLowerCase().includes(q);
      if (!toolMatch && !decisionMatch && !idMatch && !argsMatch) return false;
    }
    return true;
  });

  return (
    <AppShell>
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-6 border-b border-gray-800">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
              <ForensicsIcon className="w-5 h-5" />
            </div>
            <h2 className="text-xl font-bold tracking-tight text-white">Execution Forensics</h2>
          </div>
          <p className="text-xs text-gray-400 mt-1">
            Deep forensic timeline, payload verification, cryptographic telemetry, and role-authorized inspection.
          </p>
        </div>

        {/* Sensitive data reveal permission indicator */}
        <div className="flex items-center gap-2">
          <span
            className={`px-2.5 py-1 rounded-full text-[11px] font-mono border ${
              canReveal
                ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/20"
                : "bg-gray-800 text-gray-400 border-gray-700"
            }`}
          >
            {canReveal ? "✓ Plaintext Reveal Authorized" : "🔒 Sensitive Keys Redacted"}
          </span>
        </div>
      </div>

      {/* Error alert */}
      {error && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center justify-between">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setError(null)}
            className="text-gray-400 hover:text-white"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Main Forensics Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Left: Execution Runs Selector */}
        <div className="lg:col-span-1 space-y-4">
          <div className="p-4 rounded-2xl bg-gray-900/60 border border-gray-800/80 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-400 font-mono">
                Execution Sessions
              </h3>
              <span className="text-[10px] text-gray-500 font-mono">{runs.length} runs</span>
            </div>

            {isLoadingRuns ? (
              <div className="py-8 text-center text-xs text-gray-500">Loading runs...</div>
            ) : runs.length === 0 ? (
              <div className="py-8 text-center text-xs text-gray-500">No execution runs recorded.</div>
            ) : (
              <div className="space-y-1.5 max-h-[500px] overflow-y-auto pr-1">
                {runs.map((r) => {
                  const isSelected = r.id === selectedRunId;
                  return (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => setSelectedRunId(r.id)}
                      className={`w-full text-left p-3 rounded-xl border text-xs transition-colors ${
                        isSelected
                          ? "bg-indigo-500/15 border-indigo-500/40 text-white shadow-xs"
                          : "bg-gray-950/50 border-gray-800/80 text-gray-300 hover:bg-gray-900 hover:border-gray-700"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className="font-semibold text-gray-200 truncate font-mono">
                          Agent {r.agent_id.slice(0, 8)}
                        </span>
                        <RunStatusBadge status={r.status} />
                      </div>
                      <div className="flex items-center justify-between text-[10px] text-gray-400 font-mono">
                        <span className="truncate max-w-[120px]">{r.trace_id || r.id.slice(0, 8)}</span>
                        <span>{formatDate(r.created_at)}</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Active Run Overview Card */}
          {activeRun && (
            <div className="p-4 rounded-2xl bg-gray-900/60 border border-gray-800/80 space-y-2.5 text-xs">
              <div className="flex items-center justify-between border-b border-gray-800 pb-2">
                <span className="text-gray-400">Run ID</span>
                <span className="font-mono text-gray-200 truncate max-w-[120px]">{activeRun.id}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-800 pb-2">
                <span className="text-gray-400">Environment</span>
                <span className="font-mono text-gray-300">{activeRun.environment}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-800 pb-2">
                <span className="text-gray-400">Invocations</span>
                <span className="font-mono text-indigo-400 font-semibold">{invocations.length}</span>
              </div>
              <div className="pt-1">
                <Link
                  href={`/runs/${activeRun.id}`}
                  className="w-full inline-flex items-center justify-center gap-1.5 py-1.5 px-3 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-200 text-xs font-medium transition-colors"
                >
                  <span>Open Full Session Inspector</span>
                  <span>→</span>
                </Link>
              </div>
            </div>
          )}
        </div>

        {/* Right: Invocations Timeline & Forensics Inspector */}
        <div className="lg:col-span-3 space-y-4">
          {/* Filters Bar */}
          <div className="p-4 rounded-2xl bg-gray-900/60 border border-gray-800/80 flex flex-col sm:flex-row gap-3 items-center justify-between">
            <div className="w-full sm:w-72">
              <input
                type="text"
                placeholder="Filter invocations by tool or action..."
                value={searchFilter}
                onChange={(e) => setSearchFilter(e.target.value)}
                className="w-full px-3 py-1.5 bg-gray-950 border border-gray-800 rounded-lg text-xs text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-1 focus:ring-indigo-500"
              />
            </div>

            <div className="flex items-center gap-2 w-full sm:w-auto">
              {(["ALL", "COMPLETED", "FAILED", "TIMED_OUT", "PENDING"] as const).map((status) => (
                <button
                  key={status}
                  type="button"
                  onClick={() => setStatusFilter(status)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-mono transition-colors ${
                    statusFilter === status
                      ? "bg-indigo-600 text-white font-semibold"
                      : "bg-gray-950 text-gray-400 hover:bg-gray-800 border border-gray-800"
                  }`}
                >
                  {status}
                </button>
              ))}
            </div>
          </div>

          {/* Timeline Container */}
          <div className="p-6 rounded-2xl bg-gray-900/60 border border-gray-800/80">
            {isLoadingInvocations ? (
              <div className="py-16 text-center text-xs text-gray-500">
                <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-2" />
                Loading forensic timeline...
              </div>
            ) : filteredInvocations.length === 0 ? (
              <div className="py-16 text-center text-xs text-gray-500">
                No tool invocations recorded for this filter criteria.
              </div>
            ) : (
              <InvocationTimeline
                invocations={filteredInvocations}
                isLoading={isLoadingInvocations}
                onSelectInvocation={(inv) => setSelectedInvocation(inv)}
              />
            )}
          </div>
        </div>
      </div>

      {/* Forensics Detail Drawer */}
      <InvocationDetailDrawer
        invocation={selectedInvocation}
        isOpen={!!selectedInvocation}
        onClose={() => setSelectedInvocation(null)}
      />
    </AppShell>
  );
}
