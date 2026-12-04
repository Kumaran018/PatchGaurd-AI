import React, { useState } from "react";

const STEPS = [
  {
    id: "scanner",
    title: "1. Scanner Bot (AST/Semgrep)",
    subtitle: "CWE-89, CWE-95, CWE-798, CWE-78, CWE-327 + ML Filter",
  },
  {
    id: "patcher",
    title: "2. Patcher Bot (LibCST)",
    subtitle: "Deterministic CST Rewrite & Formatting Preservation",
  },
  {
    id: "verifier",
    title: "3. Verifier Bot (Sandbox Tests)",
    subtitle: "Docker / Pytest Exploit & Functional Verification",
  },
];

function getStepStatus({ stepIndex, isRunning, activePhase, report }) {
  if (isRunning) {
    if (stepIndex < activePhase) return "completed";
    if (stepIndex === activePhase) return "running";
    return "pending";
  }
  if (!report) return "idle";
  if (stepIndex === 0 || stepIndex === 1) return "completed";
  if (stepIndex === 2) return report.test_passed ? "passed" : "failed";
  return "idle";
}

function StatusBadge({ status }) {
  const styles = {
    idle: "bg-[#F5EEF6] text-[#1C1E21]/70 border-[#EBE0E8] dark:bg-[#091115] dark:text-slate-400 dark:border-[#1A2830]",
    pending:
      "bg-[#F5EEF6] text-[#1C1E21]/70 border-[#EBE0E8] dark:bg-[#091115] dark:text-slate-400 dark:border-[#1A2830]",
    running:
      "bg-indigo-500/15 text-indigo-700 border-indigo-400/50 dark:bg-emerald-500/15 dark:text-[#10B981] dark:border-emerald-500/40 animate-pulse",
    completed:
      "bg-emerald-500/15 text-emerald-700 border-emerald-500/40 dark:text-[#10B981]",
    passed:
      "bg-emerald-500/15 text-emerald-700 border-emerald-500/40 dark:text-[#10B981]",
    failed:
      "bg-rose-500/15 text-rose-700 border-rose-500/40 dark:text-rose-300",
  };

  const labels = {
    idle: "Idle",
    pending: "Queued",
    running: "Running...",
    completed: "Done",
    passed: "Passed",
    failed: "Failed",
  };

  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${styles[status]}`}
    >
      {labels[status]}
    </span>
  );
}

export default function PipelineBar({ isRunning, activePhase, report }) {
  const logs = report?.agent_logs || [];
  const [logsExpanded, setLogsExpanded] = useState(true);

  return (
    <section className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-[#1C1E21] dark:text-slate-200">
          Live Deterministic Agent Pipeline
        </h2>
        {report && (
          <div className="flex items-center gap-2 text-xs text-[#1C1E21]/65 dark:text-slate-400">
            <span>Retries: {report.retry_count} / 3</span>
            <span className="text-[#EBE0E8] dark:text-slate-600">•</span>
            <span className="text-indigo-600 dark:text-[#10B981] font-semibold">
              Engine: 100% Zero-LLM
            </span>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {STEPS.map((step, index) => {
          const status = getStepStatus({
            stepIndex: index,
            isRunning,
            activePhase,
            report,
          });
          const borderClass =
            status === "running"
              ? "border-indigo-400/70 bg-[#F5EEF6] dark:border-emerald-500/60 dark:bg-emerald-950/25"
              : status === "failed"
              ? "border-rose-400/60 bg-rose-50/70 dark:border-rose-500/50 dark:bg-rose-950/20"
              : status === "passed" || status === "completed"
              ? "border-emerald-500/40 bg-emerald-50/50 dark:bg-emerald-950/15"
              : "border-[#EBE0E8] bg-[#FAF6F0] dark:border-[#1A2830] dark:bg-[#060B0E]/70";

          return (
            <div
              key={step.id}
              className={`relative rounded-xl border p-3 transition-colors ${borderClass}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold text-[#1C1E21] dark:text-slate-100">
                    {step.title}
                  </div>
                  <div className="text-xs text-[#1C1E21]/65 dark:text-slate-400 mt-0.5">
                    {step.subtitle}
                  </div>
                </div>
                <StatusBadge status={status} />
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-3 rounded-xl border border-[#EBE0E8] bg-[#FAF6F0] dark:border-[#1A2830] dark:bg-[#060B0E] p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#1C1E21]/75 dark:text-slate-400">
              Agent Execution Logs
            </span>
            {logs.length > 0 && (
              <span className="px-2 py-0.5 rounded-full text-[11px] font-mono bg-[#F5EEF6] text-indigo-700 border border-[#EBE0E8] dark:bg-[#0D151A] dark:text-[#10B981] dark:border-[#1A2830]">
                {logs.length} line{logs.length === 1 ? "" : "s"}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={() => setLogsExpanded((prev) => !prev)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium border border-[#EBE0E8] bg-[#FFFBF5] hover:bg-[#F5EEF6] text-[#1C1E21] dark:border-[#1A2830] dark:bg-[#0D151A] dark:hover:bg-[#132027] dark:text-slate-300 transition-colors"
          >
            {logsExpanded ? "Collapse Logs" : "Expand Logs"}
            <svg
              className={`h-3.5 w-3.5 transition-transform ${
                logsExpanded ? "rotate-180" : ""
              }`}
              viewBox="0 0 20 20"
              fill="currentColor"
              aria-hidden="true"
            >
              <path
                fillRule="evenodd"
                d="M5.23 7.21a.75.75 0 011.06.02L10 11.168l3.71-3.938a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z"
                clipRule="evenodd"
              />
            </svg>
          </button>
        </div>

        {logsExpanded && (
          <div className="mt-2">
            {isRunning ? (
              <div className="text-xs font-mono text-indigo-600 dark:text-[#10B981]">
                Executing deterministic LangGraph StateGraph workflow...
              </div>
            ) : logs.length === 0 ? (
              <div className="text-xs font-mono text-[#1C1E21]/50 dark:text-slate-500">
                Click &quot;Scan &amp; Fix Code&quot; to run Scanner, Patcher, and Verifier nodes.
              </div>
            ) : (
              <div className="max-h-36 overflow-y-auto space-y-1 font-mono text-xs">
                {logs.map((entry, idx) => {
                  const color = entry.startsWith("[scanner]")
                    ? "text-orange-700 dark:text-amber-300"
                    : entry.startsWith("[ml-filter]")
                    ? "text-indigo-700 dark:text-teal-300"
                    : entry.startsWith("[patcher]")
                    ? "text-sky-700 dark:text-sky-300"
                    : entry.includes("FAILED") || entry.includes("failed")
                    ? "text-rose-700 dark:text-rose-400"
                    : "text-emerald-700 dark:text-[#10B981]";
                  return (
                    <div key={idx} className={color}>
                      {entry}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
