import React from "react";

export default function HistoryDrawer({
  history,
  loading,
  error,
  selectedId,
  onSelectReport,
  onRefresh,
}) {
  return (
    <section className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] overflow-hidden shadow-sm">
      <div className="flex items-center justify-between px-4 py-3 border-b border-[#EBE0E8] bg-[#F5EEF6]/70 dark:border-[#1A2830] dark:bg-[#091115]">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#1C1E21] dark:text-slate-200">
            Scan History
          </h2>
          <p className="text-xs text-[#1C1E21]/65 dark:text-slate-400">
            Past deterministic reviews persisted via MongoDB / SQLite fallback
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="px-3 py-1.5 rounded-lg text-xs font-medium bg-[#FFFBF5] hover:bg-[#FAF6F0] text-[#1C1E21] border border-[#EBE0E8] dark:bg-[#0D151A] dark:hover:bg-[#132027] dark:text-slate-200 dark:border-[#1A2830] transition-colors"
        >
          Refresh
        </button>
      </div>

      {error && (
        <div className="m-4 rounded-lg border border-rose-500/40 bg-rose-50 dark:bg-rose-950/30 px-3 py-2 text-xs text-rose-700 dark:text-rose-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="p-6 text-center text-sm text-[#1C1E21]/65 dark:text-slate-400">
          Loading scan history...
        </div>
      ) : history.length === 0 ? (
        <div className="p-6 text-center text-sm text-[#1C1E21]/50 dark:text-slate-500">
          No scan reports recorded yet.
        </div>
      ) : (
        <div className="divide-y divide-[#EBE0E8] dark:divide-[#1A2830]/80 max-h-[520px] overflow-y-auto">
          {history.map((item) => {
            const isSelected = item.id === selectedId;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectReport(item)}
                className={`w-full text-left px-4 py-3 flex flex-wrap items-center justify-between gap-3 transition-colors ${
                  isSelected
                    ? "bg-[#F5EEF6] border-l-2 border-l-indigo-500 dark:bg-emerald-950/30 dark:border-l-[#10B981]"
                    : "hover:bg-[#F5EEF6]/50 dark:hover:bg-[#132027]/60"
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-[#1C1E21] dark:text-slate-100">
                      {item.filename || "snippet.py"}
                    </span>
                    <span className="text-xs font-mono text-[#1C1E21]/45 dark:text-slate-500">
                      {item.id.slice(0, 8)}
                    </span>
                  </div>
                  <div className="text-xs text-[#1C1E21]/65 dark:text-slate-400 mt-0.5">
                    {new Date(item.created_at).toLocaleString()} •{" "}
                    {item.vulnerabilities?.length || 0} issue(s) • DB:{" "}
                    {item.storage_backend}
                  </div>
                </div>

                <span
                  className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                    item.test_passed
                      ? "bg-emerald-500/15 text-emerald-700 dark:text-[#10B981] border-emerald-500/40"
                      : "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/40"
                  }`}
                >
                  {item.test_passed ? "Tests Passed" : "Tests Failed"}
                </span>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
