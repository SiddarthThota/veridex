"use client";

import React, { useEffect, useMemo, useState } from "react";
import type { AgentRunResponse, ToolInvocationRequest } from "@/types/runs";
import type { ToolResponse, ToolVersionResponse } from "@/types/tools";
import { fetchTools, fetchToolVersions } from "@/lib/tools/tools-api";
import { invokeTool, RunApiError } from "@/lib/runs/runs-api";
import { ToolStatusBadge } from "@/components/tools/tool-status-badge";
import {
  formatAccessType,
  formatApprovalRequirement,
  formatToolRiskLevel,
  formatToolVersionStatus,
} from "@/lib/tools/tools-formatters";
import { JsonArgumentEditor } from "@/components/common/json-argument-editor";

interface InvokeToolModalProps {
  isOpen: boolean;
  run: AgentRunResponse;
  onClose: () => void;
  onSuccess: () => void;
}

export function InvokeToolModal({
  isOpen,
  run,
  onClose,
  onSuccess,
}: InvokeToolModalProps) {
  // Tool Catalog State
  const [tools, setTools] = useState<ToolResponse[]>([]);
  const [isToolsLoading, setIsToolsLoading] = useState(false);
  const [toolsError, setToolsError] = useState<string | null>(null);

  // Selection State
  const [selectedToolId, setSelectedToolId] = useState<string>("");
  const [toolVersions, setToolVersions] = useState<ToolVersionResponse[]>([]);
  const [isVersionsLoading, setIsVersionsLoading] = useState(false);
  const [selectedVersionId, setSelectedVersionId] = useState<string>("");

  // Manual Mode fallback for advanced/custom UUID entry
  const [isManualMode, setIsManualMode] = useState(false);
  const [manualToolId, setManualToolId] = useState("");
  const [manualVersionId, setManualVersionId] = useState("");

  // Invocation Arguments & Submission
  const [argsJson, setArgsJson] = useState('{\n  "query": "SELECT * FROM audit_logs"\n}');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitNotice, setSubmitNotice] = useState<{
    type: "success" | "warning" | "denial";
    message: string;
    details?: string;
  } | null>(null);

  // Clipboard tracking
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const handleCopy = async (text: string, key: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 2000);
    } catch {
      // ignore clipboard error
    }
  };

  // 1. Fetch Organization Tools on Open
  useEffect(() => {
    if (!isOpen) return;

    let ignore = false;
    async function loadCatalog() {
      setIsToolsLoading(true);
      setToolsError(null);
      try {
        const response = await fetchTools(0, 100);
        if (!ignore) {
          const items = response.items || [];
          setTools(items);

          // Find first active tool or first available tool
          const defaultTool = items.find((t) => t.status === "ACTIVE") || items[0];
          if (defaultTool) {
            setSelectedToolId(defaultTool.id);
            setManualToolId(defaultTool.id);
          }
        }
      } catch (err) {
        if (!ignore) {
          setToolsError(err instanceof Error ? err.message : "Failed to load tools catalog");
        }
      } finally {
        if (!ignore) {
          setIsToolsLoading(false);
        }
      }
    }

    loadCatalog();

    return () => {
      ignore = true;
    };
  }, [isOpen]);

  // 2. Fetch Versions when selectedToolId changes
  useEffect(() => {
    if (!selectedToolId || !isOpen) return;

    let ignore = false;
    async function loadVersions() {
      setIsVersionsLoading(true);
      try {
        const versions = await fetchToolVersions(selectedToolId);
        if (!ignore) {
          // Sort versions: PUBLISHED first, then by created_at descending
          const sorted = [...versions].sort((a, b) => {
            if (a.status === "PUBLISHED" && b.status !== "PUBLISHED") return -1;
            if (a.status !== "PUBLISHED" && b.status === "PUBLISHED") return 1;
            return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
          });

          setToolVersions(sorted);

          // Auto-select latest PUBLISHED version, or first version if no published version
          const published = sorted.find((v) => v.status === "PUBLISHED");
          const target = published || sorted[0];
          if (target) {
            setSelectedVersionId(target.id);
            setManualVersionId(target.id);
          } else {
            setSelectedVersionId("");
            setManualVersionId("");
          }
        }
      } catch {
        if (!ignore) {
          setToolVersions([]);
          setSelectedVersionId("");
          setManualVersionId("");
        }
      } finally {
        if (!ignore) {
          setIsVersionsLoading(false);
        }
      }
    }

    loadVersions();

    return () => {
      ignore = true;
    };
  }, [selectedToolId, isOpen]);

  // Currently selected tool and version entities
  const selectedTool = useMemo(
    () => tools.find((t) => t.id === selectedToolId) || null,
    [tools, selectedToolId]
  );

  const selectedVersion = useMemo(
    () => toolVersions.find((v) => v.id === selectedVersionId) || null,
    [toolVersions, selectedVersionId]
  );

  // Handle Tool Selector change
  const handleToolSelect = (toolId: string) => {
    setSelectedToolId(toolId);
    setManualToolId(toolId);
    setSelectedVersionId("");
    setManualVersionId("");
    setSubmitError(null);
    setSubmitNotice(null);
  };

  // Handle Version Selector change
  const handleVersionSelect = (versionId: string) => {
    setSelectedVersionId(versionId);
    setManualVersionId(versionId);
    setSubmitError(null);
    setSubmitNotice(null);
  };

  // Effective IDs based on mode
  const effectiveToolId = isManualMode ? manualToolId.trim() : selectedToolId;
  const effectiveVersionId = isManualMode ? manualVersionId.trim() : selectedVersionId;

  // Validation Checks
  const isToolInactive = selectedTool !== null && selectedTool.status !== "ACTIVE";
  const isVersionUnpublished = selectedVersion !== null && selectedVersion.status !== "PUBLISHED";
  const hasNoVersions = !isVersionsLoading && selectedTool !== null && toolVersions.length === 0;

  // Cross-organization validation
  const isCrossOrgTool = Boolean(
    selectedTool &&
    selectedTool.organization_id &&
    run.organization_id &&
    selectedTool.organization_id !== run.organization_id
  );

  // Disable dispatch if validation fails
  const isDispatchDisabled =
    isSubmitting ||
    !effectiveToolId ||
    !effectiveVersionId ||
    run.status !== "RUNNING" ||
    (!isManualMode && (isToolInactive || isVersionUnpublished || hasNoVersions || isCrossOrgTool));

  // Form Submission
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    setSubmitNotice(null);

    if (run.status !== "RUNNING") {
      setSubmitError(`Cannot invoke tools in session with status '${run.status}'. Run must be RUNNING.`);
      return;
    }

    if (!effectiveToolId || !effectiveVersionId) {
      setSubmitError("Both Tool UUID and Tool Version UUID are required.");
      return;
    }

    // Cross-organization check
    if (selectedTool && selectedTool.organization_id !== run.organization_id) {
      setSubmitError(
        `Selected tool belongs to organization '${selectedTool.organization_id}', which does not match active session organization '${run.organization_id}'.`
      );
      return;
    }

    // Version publication check
    if (!isManualMode && selectedVersion && selectedVersion.status !== "PUBLISHED") {
      setSubmitError(
        `Tool version '${selectedVersion.version}' is ${selectedVersion.status}. The Governance Gateway requires PUBLISHED tool versions for execution.`
      );
      return;
    }

    let parsedArgs: Record<string, unknown> = {};
    if (argsJson.trim()) {
      try {
        parsedArgs = JSON.parse(argsJson);
      } catch {
        setSubmitError("Invocation arguments must be valid JSON.");
        return;
      }
    }

    setIsSubmitting(true);
    try {
      const payload: ToolInvocationRequest = {
        agent_id: run.agent_id,
        tool_id: effectiveToolId,
        tool_version_id: effectiveVersionId,
        arguments: parsedArgs,
      };

      const result = await invokeTool(run.id, payload);

      if (result.decision === "ALLOW") {
        setSubmitNotice({
          type: "success",
          message: "Tool invocation dispatched successfully and allowed by Governance Gateway.",
        });
        setTimeout(() => {
          onSuccess();
          onClose();
        }, 800);
      } else if (result.decision === "REQUIRE_APPROVAL") {
        setSubmitNotice({
          type: "warning",
          message: "Governance Decision: APPROVAL REQUIRED",
          details: result.reason || "This invocation requires human approval before execution can proceed.",
        });
        onSuccess();
      } else if (result.decision === "DENY") {
        const codes = (result.violation_codes || []).join(", ");
        setSubmitNotice({
          type: "denial",
          message: `Governance Decision: DENIED ${codes ? `(${codes})` : ""}`,
          details: result.reason || "The Governance Gateway denied this invocation request.",
        });
        onSuccess();
      }
    } catch (err) {
      const msg = err instanceof RunApiError ? err.detail : err instanceof Error ? err.message : "Tool invocation failed";
      setSubmitError(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!isOpen) return null;

  const riskConfig = selectedTool ? formatToolRiskLevel(selectedTool.risk_level) : null;
  const accessConfig = selectedTool ? formatAccessType(selectedTool.access_type) : null;
  const apprConfig = selectedTool ? formatApprovalRequirement(selectedTool.approval_requirement) : null;
  const verConfig = selectedVersion ? formatToolVersionStatus(selectedVersion.status) : null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-in fade-in duration-150">
      <div className="relative w-full max-w-2xl rounded-2xl bg-gray-900 border border-gray-800 shadow-2xl flex flex-col max-h-[90vh] overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 border-b border-gray-800 bg-gray-950/60 flex items-center justify-between">
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-bold text-white tracking-tight">
                Invoke Governed Tool
              </h3>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-medium bg-purple-500/10 text-purple-400 border border-purple-500/20">
                Active Session
              </span>
            </div>
            <p className="text-xs text-gray-400 mt-0.5 font-mono">
              Run: {run.id.slice(0, 8)}... • Agent: {run.agent_id.slice(0, 8)}...
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="text-gray-400 hover:text-white p-1.5 rounded-lg hover:bg-gray-800 transition-colors"
          >
            ✕
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="p-6 overflow-y-auto space-y-5">
          {/* Submit Error Banner */}
          {submitError && (
            <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-start gap-2">
              <span className="text-rose-400 font-bold shrink-0">✕</span>
              <div className="leading-relaxed">{submitError}</div>
            </div>
          )}

          {/* Submit Decision Notice Banner */}
          {submitNotice && (
            <div
              className={`p-3.5 rounded-xl border text-xs flex items-start gap-2 ${
                submitNotice.type === "success"
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : submitNotice.type === "warning"
                  ? "bg-amber-500/10 border-amber-500/30 text-amber-300"
                  : "bg-rose-500/10 border-rose-500/30 text-rose-300"
              }`}
            >
              <span className="font-bold shrink-0">
                {submitNotice.type === "success" ? "✓" : "⚠️"}
              </span>
              <div>
                <div className="font-semibold">{submitNotice.message}</div>
                {submitNotice.details && (
                  <div className="text-[11px] opacity-90 mt-0.5 leading-relaxed">
                    {submitNotice.details}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Catalog loading error */}
          {toolsError && (
            <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-300">
              Failed to load organization tools: {toolsError}
            </div>
          )}

          <form id="invoke-tool-form" onSubmit={handleSubmit} className="space-y-4">
            {/* Mode Switcher */}
            <div className="flex items-center justify-between pb-1">
              <span className="text-xs font-semibold uppercase tracking-wider text-gray-400">
                Tool Selection
              </span>
              <button
                type="button"
                onClick={() => setIsManualMode(!isManualMode)}
                className="text-[11px] text-purple-400 hover:text-purple-300 underline underline-offset-2 transition-colors font-medium"
              >
                {isManualMode ? "← Switch to Catalog Selector" : "Manual UUID Entry →"}
              </button>
            </div>

            {/* CATALOG SELECTOR MODE */}
            {!isManualMode ? (
              <div className="space-y-4">
                {/* 1. Tool Dropdown */}
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-gray-300">
                    Governed Tool <span className="text-purple-400">*</span>
                  </label>
                  {isToolsLoading ? (
                    <div className="px-3 py-2 rounded-xl bg-gray-950 border border-gray-800 text-xs text-gray-500 animate-pulse">
                      Loading organization tools catalog...
                    </div>
                  ) : tools.length === 0 ? (
                    <div className="px-3 py-2.5 rounded-xl bg-gray-950 border border-dashed border-gray-800 text-xs text-gray-400">
                      No tools found in this organization. Register tools in the Tool Catalog first.
                    </div>
                  ) : (
                    <select
                      value={selectedToolId}
                      onChange={(e) => handleToolSelect(e.target.value)}
                      className="w-full px-3 py-2 rounded-xl bg-gray-950 border border-gray-800 text-xs text-gray-200 focus:outline-none focus:border-purple-500"
                    >
                      {tools.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name} ({t.slug}) — [{t.status}] • Risk: {t.risk_level}
                        </option>
                      ))}
                    </select>
                  )}
                </div>

                {/* Selected Tool Posture Metadata */}
                {selectedTool && (
                  <div className="p-3 rounded-xl bg-gray-950/70 border border-gray-800/80 space-y-2 text-xs">
                    <div className="flex flex-wrap items-center gap-2">
                      <ToolStatusBadge status={selectedTool.status} size="sm" />
                      {riskConfig && (
                        <span className={`px-2 py-0.5 rounded text-[10px] font-medium border ${riskConfig.badgeClass}`}>
                          {riskConfig.label}
                        </span>
                      )}
                      {accessConfig && (
                        <span className={`px-2 py-0.5 rounded text-[10px] font-medium border ${accessConfig.badgeClass}`}>
                          {accessConfig.label}
                        </span>
                      )}
                      {apprConfig && (
                        <span className={`px-2 py-0.5 rounded text-[10px] font-medium border ${apprConfig.badgeClass}`}>
                          {apprConfig.label}
                        </span>
                      )}
                    </div>

                    {/* Tool UUID readout */}
                    <div className="flex items-center justify-between text-[11px] pt-1 border-t border-gray-800/50">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="text-gray-500 shrink-0 font-medium">Tool UUID:</span>
                        <span className="font-mono text-purple-300 truncate select-all">{selectedTool.id}</span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleCopy(selectedTool.id, "tool-uuid")}
                        className="text-[10px] px-2 py-0.5 rounded bg-gray-800 hover:bg-gray-700 text-gray-300 hover:text-white transition-colors border border-gray-700/60 font-mono shrink-0 ml-2"
                      >
                        {copiedKey === "tool-uuid" ? "✓ Copied" : "Copy"}
                      </button>
                    </div>

                    {/* Tool Inactive Warning */}
                    {isToolInactive && (
                      <div className="p-2 rounded-lg bg-amber-500/10 border border-amber-500/20 text-[11px] text-amber-300">
                        ⚠️ Tool status is <strong>{selectedTool.status}</strong>. Only ACTIVE tools can be invoked in a session.
                      </div>
                    )}
                  </div>
                )}

                {/* 2. Tool Version Dropdown */}
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-gray-300">
                    Tool Version <span className="text-purple-400">*</span>
                  </label>
                  {isVersionsLoading ? (
                    <div className="px-3 py-2 rounded-xl bg-gray-950 border border-gray-800 text-xs text-gray-500 animate-pulse">
                      Loading available tool versions...
                    </div>
                  ) : hasNoVersions ? (
                    <div className="p-3 rounded-xl bg-gray-950 border border-dashed border-gray-800 text-xs text-gray-400">
                      No versions authored for this tool. Author and publish a version in the Tool Catalog.
                    </div>
                  ) : (
                    <select
                      value={selectedVersionId}
                      onChange={(e) => handleVersionSelect(e.target.value)}
                      className="w-full px-3 py-2 rounded-xl bg-gray-950 border border-gray-800 text-xs text-amber-300 font-mono focus:outline-none focus:border-purple-500"
                    >
                      {toolVersions.map((v) => (
                        <option key={v.id} value={v.id}>
                          v{v.version} — [{v.status}] ({v.id.slice(0, 8)}...)
                        </option>
                      ))}
                    </select>
                  )}
                </div>

                {/* Selected Version Readout & Lifecycle Warnings */}
                {selectedVersion && (
                  <div className="p-3 rounded-xl bg-gray-950/70 border border-gray-800/80 space-y-2 text-xs">
                    <div className="flex items-center justify-between text-[11px]">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="text-gray-500 shrink-0 font-medium">Version UUID:</span>
                        <span className="font-mono text-amber-400 truncate select-all">{selectedVersion.id}</span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleCopy(selectedVersion.id, "ver-uuid")}
                        className="text-[10px] px-2 py-0.5 rounded bg-gray-800 hover:bg-gray-700 text-gray-300 hover:text-white transition-colors border border-gray-700/60 font-mono shrink-0 ml-2"
                      >
                        {copiedKey === "ver-uuid" ? "✓ Copied" : "Copy"}
                      </button>
                    </div>

                    {verConfig && (
                      <div className="flex items-center gap-2 pt-1 border-t border-gray-800/50">
                        <span className="text-[10px] text-gray-500 font-medium uppercase">Lifecycle:</span>
                        <span className={`px-2 py-0.5 rounded text-[10px] font-medium border ${verConfig.badgeClass}`}>
                          {verConfig.label}
                        </span>
                        {selectedVersion.description && (
                          <span className="text-[11px] text-gray-400 truncate ml-1">
                            {selectedVersion.description}
                          </span>
                        )}
                      </div>
                    )}

                    {/* Unpublished Version Warning (Requirement 6) */}
                    {isVersionUnpublished && (
                      <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-[11px] text-rose-300 leading-relaxed">
                        ⚠️ <strong>Unpublished Version Guard</strong>: Tool version &apos;{selectedVersion.version}&apos; is <strong>{selectedVersion.status}</strong>. The Governance Gateway strictly requires <strong>PUBLISHED</strong> tool versions for execution. This invocation will be blocked.
                      </div>
                    )}
                  </div>
                )}
              </div>
            ) : (
              /* MANUAL UUID ENTRY FALLBACK MODE */
              <div className="space-y-4 p-4 rounded-xl bg-gray-950/60 border border-gray-800/80">
                <div className="text-[11px] text-gray-400 pb-1">
                  Manual UUID entry mode allows testing arbitrary or external identifiers. Ensure identifiers belong to organization <code className="text-purple-300 font-mono">{run.organization_id}</code>.
                </div>

                <div>
                  <label className="block text-xs font-medium text-gray-300 mb-1">
                    Tool UUID <span className="text-purple-400">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={manualToolId}
                    onChange={(e) => setManualToolId(e.target.value)}
                    placeholder="e.g. 11111111-2222-3333-4444-555555555555"
                    className="w-full px-3 py-2 rounded-xl bg-gray-950 border border-gray-800 text-xs text-white placeholder-gray-600 focus:outline-none focus:border-purple-500 font-mono"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-gray-300 mb-1">
                    Tool Version UUID <span className="text-purple-400">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={manualVersionId}
                    onChange={(e) => setManualVersionId(e.target.value)}
                    placeholder="e.g. 66666666-7777-8888-9999-000000000000"
                    className="w-full px-3 py-2 rounded-xl bg-gray-950 border border-gray-800 text-xs text-white placeholder-gray-600 focus:outline-none focus:border-purple-500 font-mono"
                  />
                </div>
              </div>
            )}

            {/* 3. Invocation Arguments (JSON Editor with Template Support) */}
            <div className="pt-2">
              <JsonArgumentEditor
                value={argsJson}
                onChange={setArgsJson}
                inputSchema={selectedVersion?.input_schema}
                label="Invocation Arguments (JSON)"
                placeholder='{\n  "query": "SELECT * FROM audit_logs"\n}'
              />
            </div>
          </form>
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-gray-800 bg-gray-950/80 flex items-center justify-between">
          <div className="text-[11px] text-gray-500">
            {isVersionUnpublished && !isManualMode ? (
              <span className="text-rose-400 font-medium">
                Blocked: Version must be PUBLISHED to invoke
              </span>
            ) : isToolInactive && !isManualMode ? (
              <span className="text-amber-400 font-medium">
                Blocked: Tool must be ACTIVE to invoke
              </span>
            ) : isCrossOrgTool ? (
              <span className="text-rose-400 font-medium">
                Blocked: Cross-organization tool mismatch
              </span>
            ) : (
              <span>Deterministic Policy & Risk Pre-Evaluation</span>
            )}
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="py-2 px-4 rounded-xl bg-gray-800 hover:bg-gray-700 text-gray-300 text-xs font-medium transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              form="invoke-tool-form"
              disabled={isDispatchDisabled}
              className="py-2 px-4 rounded-xl bg-purple-600 hover:bg-purple-500 disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-medium transition-colors shadow-sm shadow-purple-600/20 flex items-center gap-2"
            >
              {isSubmitting ? (
                <>
                  <span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  <span>Evaluating & Invoking...</span>
                </>
              ) : (
                <span>Dispatch Invocation</span>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
