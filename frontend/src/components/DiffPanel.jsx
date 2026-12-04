import React, { useEffect, useRef, useState } from "react";
import { DiffEditor } from "@monaco-editor/react";

function buildPatchedFilename(rawName) {
  const trimmed = (rawName || "").trim();
  if (!trimmed) return "patched_code.py";
  const base = trimmed.replace(/\.py$/i, "");
  return base ? `${base}_patched.py` : "patched_code.py";
}

export default function DiffPanel({ report, filename, isDark }) {
  const originalCode = report?.source_code || "";
  const patchedCode = report?.patched_code || "";
  const hasReport = Boolean(report);

  const [copied, setCopied] = useState(false);
  const copyTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    setCopied(false);
  }, [patchedCode]);

  const handleCopyPatched = async () => {
    if (!patchedCode) return;
    try {
      await navigator.clipboard.writeText(patchedCode);
      setCopied(true);
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  const handleDownloadPatched = () => {
    if (!patchedCode) return;
    const downloadName = buildPatchedFilename(report?.filename || filename);
    const blob = new Blob([patchedCode], {
      type: "text/x-python;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = downloadName;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
  };

  return (
    <section className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] overflow-hidden shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-[#EBE0E8] bg-[#F5EEF6]/70 dark:border-[#1A2830] dark:bg-[#091115]">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#1C1E21] dark:text-slate-200">
            Side-by-Side Security Diff
          </h2>
          <p className="text-xs text-[#1C1E21]/65 dark:text-slate-400">
            Original Unsafe Code (left) vs. Patched Safe Code (right)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {hasReport ? (
            <>
              <button
                type="button"
                onClick={handleCopyPatched}
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-medium border transition-colors ${
                  copied
                    ? "bg-emerald-500/15 text-emerald-700 dark:text-[#10B981] border-emerald-500/40"
                    : "bg-[#FFFBF5] hover:bg-[#FAF6F0] text-[#1C1E21] border-[#EBE0E8] dark:bg-[#0D151A] dark:hover:bg-[#132027] dark:text-slate-200 dark:border-[#1A2830]"
                }`}
              >
                {copied ? (
                  <>
                    <svg
                      className="h-3.5 w-3.5"
                      viewBox="0 0 20 20"
                      fill="currentColor"
                      aria-hidden="true"
                    >
                      <path
                        fillRule="evenodd"
                        d="M16.704 5.29a1 1 0 010 1.42l-7.2 7.2a1 1 0 01-1.415 0l-3.6-3.6a1 1 0 111.414-1.42l2.893 2.894 6.493-6.494a1 1 0 011.415 0z"
                        clipRule="evenodd"
                      />
                    </svg>
                    Copied!
                  </>
                ) : (
                  <>
                    <svg
                      className="h-3.5 w-3.5"
                      viewBox="0 0 20 20"
                      fill="currentColor"
                      aria-hidden="true"
                    >
                      <path d="M8 2a2 2 0 00-2 2v1H5a2 2 0 00-2 2v9a2 2 0 002 2h7a2 2 0 002-2v-1h1a2 2 0 002-2V6.414A2 2 0 0016.414 5L14 2.586A2 2 0 0012.586 2H8zm0 2h4.586L15 6.414V13h-1V7a2 2 0 00-2-2H8V4zm-3 3h7v9H5V7z" />
                    </svg>
                    Copy Patched Code
                  </>
                )}
              </button>

              <button
                type="button"
                onClick={handleDownloadPatched}
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-medium text-white bg-gradient-to-r from-indigo-500 to-orange-400 hover:from-indigo-600 hover:to-orange-500 dark:bg-none dark:bg-emerald-500/20 dark:hover:bg-emerald-500/30 dark:text-[#10B981] dark:border dark:border-emerald-500/40 transition-all"
              >
                <svg
                  className="h-3.5 w-3.5"
                  viewBox="0 0 20 20"
                  fill="currentColor"
                  aria-hidden="true"
                >
                  <path
                    fillRule="evenodd"
                    d="M3 14a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm7-11a1 1 0 011 1v6.586l2.293-2.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 111.414-1.414L9 10.586V4a1 1 0 011-1z"
                    clipRule="evenodd"
                  />
                </svg>
                Download .py
              </button>

              <span
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border ${
                  report.test_passed
                    ? "bg-emerald-500/15 text-emerald-700 dark:text-[#10B981] border-emerald-500/40"
                    : "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/40"
                }`}
              >
                <span
                  className={`h-2 w-2 rounded-full ${
                    report.test_passed ? "bg-emerald-500" : "bg-rose-500"
                  }`}
                />
                {report.test_passed ? "Tests Passed" : "Tests Failed"}
              </span>
              <span className="px-2.5 py-1 rounded-full text-xs font-mono bg-[#FFFBF5] text-[#1C1E21] border border-[#EBE0E8] dark:bg-[#060B0E] dark:text-slate-300 dark:border-[#1A2830]">
                DB: {report.storage_backend}
              </span>
            </>
          ) : (
            <span className="px-2.5 py-1 rounded-full text-xs bg-[#FFFBF5] text-[#1C1E21]/65 border border-[#EBE0E8] dark:bg-[#060B0E] dark:text-slate-400 dark:border-[#1A2830]">
              Awaiting Scan
            </span>
          )}
        </div>
      </div>

      {hasReport ? (
        <div>
          <div className="grid grid-cols-2 text-xs font-semibold border-b border-[#EBE0E8] bg-[#FAF6F0] dark:border-[#1A2830] dark:bg-[#060B0E]">
            <div className="px-4 py-1.5 text-rose-600 dark:text-rose-300 border-r border-[#EBE0E8] dark:border-[#1A2830]">
              Original Unsafe Code
            </div>
            <div className="px-4 py-1.5 text-emerald-700 dark:text-[#10B981]">
              Patched Safe Code
            </div>
          </div>
          <div className="h-[360px] w-full">
            <DiffEditor
              height="100%"
              language="python"
              theme={isDark ? "vs-dark" : "vs"}
              original={originalCode}
              modified={patchedCode}
              options={{
                readOnly: true,
                renderSideBySide: true,
                minimap: { enabled: false },
                fontSize: 13,
                scrollBeyondLastLine: false,
                automaticLayout: true,
              }}
            />
          </div>
        </div>
      ) : (
        <div className="h-[240px] flex items-center justify-center text-sm text-[#1C1E21]/50 dark:text-slate-500">
          Run a scan to inspect the LibCST side-by-side security patch diff.
        </div>
      )}
    </section>
  );
}
