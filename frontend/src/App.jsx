import React, { useCallback, useEffect, useState } from "react";
import Editor from "@monaco-editor/react";
import { fetchHealth, fetchHistory, submitReview } from "./api";
import { CODE_SAMPLES } from "./samples";
import ThemeToggle from "./components/ThemeToggle";
import LandingPage from "./components/LandingPage";
import PipelineBar from "./components/PipelineBar";
import DiffPanel from "./components/DiffPanel";
import VulnerabilityTable from "./components/VulnerabilityTable";
import HistoryDrawer from "./components/HistoryDrawer";

const THEME_STORAGE_KEY = "patchguard_theme";

export default function App() {
  const [theme, setTheme] = useState(() => {
    try {
      const saved = localStorage.getItem(THEME_STORAGE_KEY);
      return saved === "dark" ? "dark" : "light";
    } catch {
      return "light";
    }
  });
  const isDark = theme === "dark";

  const [view, setView] = useState("landing");
  const [selectedSampleId, setSelectedSampleId] = useState(CODE_SAMPLES[0].id);
  const [filename, setFilename] = useState(CODE_SAMPLES[0].filename);
  const [sourceCode, setSourceCode] = useState(CODE_SAMPLES[0].code);

  const [activeTab, setActiveTab] = useState("workspace");
  const [isRunning, setIsRunning] = useState(false);
  const [activePhase, setActivePhase] = useState(0);
  const [error, setError] = useState("");
  const [report, setReport] = useState(null);

  const [health, setHealth] = useState(null);
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");

  useEffect(() => {
    document.documentElement.classList.toggle("dark", isDark);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage errors in restricted contexts
    }
  }, [theme, isDark]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  };

  const loadHistory = useCallback(async () => {
    setHistoryLoading(true);
    setHistoryError("");
    try {
      const data = await fetchHistory();
      setHistory(data);
    } catch (err) {
      setHistoryError(err.message || "Unable to fetch history");
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch(() => setHealth({ status: "offline", database: "unavailable" }));
    loadHistory();
  }, [loadHistory]);

  const applySampleById = (sampleId) => {
    setSelectedSampleId(sampleId);
    const found = CODE_SAMPLES.find((s) => s.id === sampleId);
    if (found) {
      setFilename(found.filename);
      setSourceCode(found.code);
    }
  };

  const handleSampleChange = (event) => {
    applySampleById(event.target.value);
  };

  const handleLaunchWorkspace = () => {
    setView("workspace");
    setActiveTab("workspace");
  };

  const handleTest6kBenchmark = () => {
    applySampleById("benchmark-6000-auth");
    setReport(null);
    setError("");
    setView("workspace");
    setActiveTab("workspace");
  };

  const handleScanAndFix = async () => {
    if (!sourceCode.trim()) {
      setError("Please enter Python source code before scanning.");
      return;
    }
    setError("");
    setIsRunning(true);
    setActivePhase(0);

    const t1 = setTimeout(() => setActivePhase(1), 250);
    const t2 = setTimeout(() => setActivePhase(2), 550);

    try {
      const result = await submitReview({
        source_code: sourceCode,
        filename: filename.trim() || "snippet.py",
      });
      setReport(result);
      await loadHistory();
    } catch (err) {
      setError(
        err.message || "Scan failed. Verify the backend is running on port 8000."
      );
    } finally {
      clearTimeout(t1);
      clearTimeout(t2);
      setIsRunning(false);
    }
  };

  const handleSelectHistoryReport = (item) => {
    setReport(item);
    setFilename(item.filename || "snippet.py");
    setSourceCode(item.source_code || "");
    setActiveTab("workspace");
  };

  if (view === "landing") {
    return (
      <LandingPage
        isDark={isDark}
        onToggleTheme={toggleTheme}
        health={health}
        onLaunchWorkspace={handleLaunchWorkspace}
        onTest6kBenchmark={handleTest6kBenchmark}
      />
    );
  }

  return (
    <div className="min-h-screen bg-[#FAF6F0] text-[#1C1E21] dark:bg-[#060B0E] dark:text-slate-100 flex flex-col transition-colors duration-200">
      {/* Workspace Header */}
      <header className="border-b border-[#EBE0E8] bg-[#FFFBF5]/90 dark:border-[#1A2830] dark:bg-[#0D151A]/95 backdrop-blur sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setView("landing")}
              title="Return to PatchGuard AI Homepage"
              className="flex items-center gap-3 text-left group cursor-pointer"
            >
              <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-indigo-500 to-orange-400 dark:from-[#10B981] dark:to-[#059669] flex items-center justify-center text-white font-bold text-sm shadow-sm">
                PG
              </div>
              <h1 className="text-lg font-bold tracking-tight text-[#1C1E21] dark:text-white group-hover:text-indigo-600 dark:group-hover:text-[#10B981] transition-colors">
                PatchGuard AI
              </h1>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <ThemeToggle isDark={isDark} onToggle={toggleTheme} />

            <nav className="inline-flex rounded-xl bg-[#FAF6F0] dark:bg-[#060B0E] p-1 border border-[#EBE0E8] dark:border-[#1A2830]">
              <button
                type="button"
                onClick={() => setActiveTab("workspace")}
                className={`px-3 py-1 rounded-lg text-xs font-semibold transition-all ${
                  activeTab === "workspace"
                    ? "bg-gradient-to-r from-indigo-500 to-orange-400 text-white dark:bg-none dark:bg-[#10B981]"
                    : "text-[#1C1E21]/70 hover:text-[#1C1E21] dark:text-slate-400 dark:hover:text-slate-200"
                }`}
              >
                Workspace
              </button>
              <button
                type="button"
                onClick={() => {
                  setActiveTab("history");
                  loadHistory();
                }}
                className={`px-3 py-1 rounded-lg text-xs font-semibold transition-all ${
                  activeTab === "history"
                    ? "bg-gradient-to-r from-indigo-500 to-orange-400 text-white dark:bg-none dark:bg-[#10B981]"
                    : "text-[#1C1E21]/70 hover:text-[#1C1E21] dark:text-slate-400 dark:hover:text-slate-200"
                }`}
              >
                Scan History ({history.length})
              </button>
            </nav>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6 space-y-6">
        {activeTab === "history" ? (
          <HistoryDrawer
            history={history}
            loading={historyLoading}
            error={historyError}
            selectedId={report?.id}
            onSelectReport={handleSelectHistoryReport}
            onRefresh={loadHistory}
          />
        ) : (
          <>
            {/* Live Agent Pipeline Bar */}
            <PipelineBar
              isRunning={isRunning}
              activePhase={activePhase}
              report={report}
            />

            {error && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-50 dark:bg-rose-950/30 px-4 py-3 text-sm text-rose-700 dark:text-rose-300">
                {error}
              </div>
            )}

            {/* Input Panel */}
            <section className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] overflow-hidden shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-[#EBE0E8] bg-[#F5EEF6]/70 dark:border-[#1A2830] dark:bg-[#091115]">
                <div className="flex flex-wrap items-center gap-3">
                  <label
                    htmlFor="sample-select"
                    className="text-xs font-semibold uppercase tracking-wider text-[#1C1E21]/75 dark:text-slate-400"
                  >
                    Load Sample
                  </label>
                  <select
                    id="sample-select"
                    value={selectedSampleId}
                    onChange={handleSampleChange}
                    className="rounded-lg bg-[#FFFBF5] border border-[#EBE0E8] dark:bg-[#060B0E] dark:border-[#1A2830] px-3 py-1.5 text-xs text-[#1C1E21] dark:text-slate-200 focus:outline-none focus:border-indigo-500 dark:focus:border-[#10B981]"
                  >
                    {CODE_SAMPLES.map((sample) => (
                      <option key={sample.id} value={sample.id}>
                        {sample.label}
                      </option>
                    ))}
                  </select>

                  <input
                    type="text"
                    aria-label="Filename"
                    value={filename}
                    onChange={(e) => setFilename(e.target.value)}
                    className="w-48 rounded-lg bg-[#FFFBF5] border border-[#EBE0E8] dark:bg-[#060B0E] dark:border-[#1A2830] px-2.5 py-1.5 text-xs font-mono text-[#1C1E21] dark:text-slate-200 focus:outline-none focus:border-indigo-500 dark:focus:border-[#10B981]"
                  />
                </div>

                <button
                  type="button"
                  onClick={handleScanAndFix}
                  disabled={isRunning}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold text-white bg-gradient-to-r from-indigo-500 to-orange-400 hover:from-indigo-600 hover:to-orange-500 dark:bg-none dark:bg-[#10B981] dark:hover:bg-[#059669] disabled:opacity-60 shadow-sm transition-all"
                >
                  {isRunning ? "Scanning & Patching..." : "Scan & Fix Code"}
                </button>
              </div>

              <div className="h-[280px] w-full">
                <Editor
                  height="100%"
                  language="python"
                  theme={isDark ? "vs-dark" : "vs"}
                  value={sourceCode}
                  onChange={(value) => setSourceCode(value ?? "")}
                  options={{
                    minimap: { enabled: false },
                    fontSize: 13,
                    scrollBeyondLastLine: false,
                    automaticLayout: true,
                    tabSize: 4,
                  }}
                />
              </div>
            </section>

            {/* Side-by-Side Diff Viewer */}
            <DiffPanel report={report} filename={filename} isDark={isDark} />

            {/* Vulnerability Summary Table */}
            {report && (
              <VulnerabilityTable vulnerabilities={report.vulnerabilities} />
            )}
          </>
        )}
      </main>
    </div>
  );
}
