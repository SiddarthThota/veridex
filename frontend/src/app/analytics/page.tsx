"use client";

/**
 * Observability & Analytics Workbench (Phase 9.7).
 *
 * Route: /analytics
 * Page Access: ADMIN, SECURITY_ANALYST, AUDITOR (AGENT_OPERATOR, VIEWER: Denied HTTP 403)
 *
 * Provides deep operational telemetry, anomaly investigation, latency distributions,
 * and time-series governance trends.
 */

import React from "react";
import { AppShell } from "@/components/layout/app-shell";
import { useAuth } from "@/components/auth/auth-context";
import { useAnalyticsDashboard } from "@/lib/analytics/use-analytics";
import { DashboardHeader } from "@/components/dashboard/dashboard-header";
import { DashboardFilters } from "@/components/dashboard/dashboard-filters";
import { GovernanceTrendsChart } from "@/components/dashboard/governance-trends-chart";
import { AnomalyPanel } from "@/components/dashboard/anomaly-panel";
import { ToolAnalyticsTable } from "@/components/dashboard/tool-analytics-table";
import { AgentAnalyticsTable } from "@/components/dashboard/agent-analytics-table";
import { AnalyticsIcon } from "@/components/ui/icons";

export default function AnalyticsWorkbenchPage() {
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
            Analytics & Observability Access Control
          </p>
          <p className="text-xs text-gray-400 mt-3 leading-relaxed">
            Detailed system observability, tool execution latencies, and anomaly detections are
            restricted to <span className="font-semibold text-gray-200">ADMIN</span>,{" "}
            <span className="font-semibold text-gray-200">SECURITY_ANALYST</span>, and{" "}
            <span className="font-semibold text-gray-200">AUDITOR</span> roles.
          </p>
        </div>
      </AppShell>
    );
  }

  return <AuthorizedAnalyticsContent />;
}

function AuthorizedAnalyticsContent() {
  const {
    range,
    setPreset,
    setCustomInterval,
    setGranularity,
    agentPage,
    setAgentPage,
    toolPage,
    setToolPage,
    autoRefreshInterval,
    setAutoRefreshInterval,
    lastUpdated,
    isRefreshing,
    refreshAll,
    trends,
    agents,
    tools,
    anomalies,
  } = useAnalyticsDashboard();

  return (
    <AppShell>
      {/* Header */}
      <div className="flex items-center justify-between pb-2 border-b border-gray-800">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
            <AnalyticsIcon className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-xl font-bold tracking-tight text-white">Observability & Deep Analytics</h2>
            <p className="text-xs text-gray-400">
              Real-time anomaly monitoring, tool execution latency percentiles, and throughput dynamics.
            </p>
          </div>
        </div>
      </div>

      <DashboardHeader
        lastUpdated={lastUpdated}
        isRefreshing={isRefreshing}
        autoRefreshInterval={autoRefreshInterval}
        onRefresh={refreshAll}
        onSetAutoRefresh={setAutoRefreshInterval}
      />

      <DashboardFilters
        range={range}
        onSetPreset={setPreset}
        onSetCustomRange={setCustomInterval}
        onSetGranularity={setGranularity}
      />

      {/* Observability Section 1: Anomaly Detector Findings */}
      <section aria-labelledby="anomaly-heading">
        <div className="mb-3">
          <h3 id="anomaly-heading" className="text-sm font-semibold uppercase tracking-wider text-gray-400 font-mono">
            Active Anomaly Surveillance
          </h3>
          <p className="text-xs text-gray-500">
            Sliding-window statistical drift detection across invocation volume and error rates.
          </p>
        </div>
        <AnomalyPanel anomalies={anomalies} onRetry={refreshAll} />
      </section>

      {/* Observability Section 2: Time Series Trends */}
      <section aria-labelledby="trends-heading">
        <div className="mb-3">
          <h3 id="trends-heading" className="text-sm font-semibold uppercase tracking-wider text-gray-400 font-mono">
            Telemetry & Decision Curves
          </h3>
          <p className="text-xs text-gray-500">
            Evaluation volume, denial frequency, and approval gating trajectories over selected time window.
          </p>
        </div>
        <GovernanceTrendsChart trends={trends} onRetry={refreshAll} />
      </section>

      {/* Observability Section 3: Tool Execution Latency & Utilization */}
      <section aria-labelledby="tools-heading">
        <div className="mb-3">
          <h3 id="tools-heading" className="text-sm font-semibold uppercase tracking-wider text-gray-400 font-mono">
            Tool SLA & Execution Performance
          </h3>
          <p className="text-xs text-gray-500">
            Execution counts, failure ratios, timeouts, and mean latency across governed tools.
          </p>
        </div>
        <ToolAnalyticsTable
          tools={tools}
          currentPage={toolPage}
          onPageChange={setToolPage}
          onRetry={refreshAll}
        />
      </section>

      {/* Observability Section 4: Agent Throughput Fleet Matrix */}
      <section aria-labelledby="fleet-heading">
        <div className="mb-3">
          <h3 id="fleet-heading" className="text-sm font-semibold uppercase tracking-wider text-gray-400 font-mono">
            Agent Fleet Throughput & Reliability
          </h3>
          <p className="text-xs text-gray-500">
            Throughput, rejection percentages, and trust scores per registered agent.
          </p>
        </div>
        <AgentAnalyticsTable
          agents={agents}
          currentPage={agentPage}
          onPageChange={setAgentPage}
          onRetry={refreshAll}
        />
      </section>
    </AppShell>
  );
}
