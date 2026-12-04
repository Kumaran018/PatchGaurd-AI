import React, { useState } from "react";
import ThemeToggle from "./ThemeToggle";
import heroBanner from "../assets/hero-banner.jpg";

const NAV_ITEMS = [
  { id: "how-it-works", label: "How it works" },
  { id: "use-cases", label: "Use cases" },
  { id: "features", label: "Features" },
  { id: "pricing", label: "Pricing" },
  { id: "faq", label: "FAQ" },
];

export default function LandingPage({
  isDark,
  onToggleTheme,
  health,
  onLaunchWorkspace,
  onTest6kBenchmark,
}) {
  const [contactOpen, setContactOpen] = useState(false);
  const [activeNavId, setActiveNavId] = useState(null);

  const dbLabel =
    health?.status === "ok"
      ? health.database === "mongodb"
        ? "MongoDB"
        : "SQLite"
      : "Offline";

  const handleReturnHome = () => {
    setContactOpen(false);
    setActiveNavId(null);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleSelectNav = (sectionId) => {
    setActiveNavId(sectionId);
    requestAnimationFrame(() => {
      const el = document.getElementById(sectionId);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
  };

  return (
    <div className="min-h-screen bg-[#FAF6F0] text-[#1C1E21] dark:bg-[#060B0E] dark:text-slate-100 flex flex-col transition-colors duration-200">
      {/* Top Navigation */}
      <header className="sticky top-0 z-20 border-b border-[#EBE0E8] bg-[#FFFBF5]/90 dark:border-[#1A2830] dark:bg-[#060B0E]/90 backdrop-blur">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
          <button
            type="button"
            onClick={handleReturnHome}
            title="PatchGuard AI Home"
            className="flex items-center gap-3 text-left group cursor-pointer"
          >
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-indigo-500 to-orange-400 dark:from-[#10B981] dark:to-[#059669] flex items-center justify-center text-white font-bold text-sm shadow-sm group-hover:scale-105 transition-transform">
              PG
            </div>
            <span className="text-base font-bold tracking-tight text-[#1C1E21] dark:text-white group-hover:text-indigo-600 dark:group-hover:text-[#10B981] transition-colors">
              PatchGuard AI
            </span>
          </button>

          <nav
            aria-label="Homepage Navigation"
            className="flex flex-wrap items-center justify-center gap-4 sm:gap-7"
          >
            {NAV_ITEMS.map((item) => {
              const isSelected = activeNavId === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleSelectNav(item.id)}
                  className={`text-sm font-medium transition-colors cursor-pointer ${
                    isSelected
                      ? "text-indigo-600 dark:text-[#10B981] underline underline-offset-4"
                      : "text-[#1C1E21]/80 hover:text-[#1C1E21] dark:text-slate-300 dark:hover:text-white"
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center gap-2.5 sm:gap-3">
            <ThemeToggle isDark={isDark} onToggle={onToggleTheme} />

            <button
              type="button"
              onClick={onLaunchWorkspace}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-white bg-gradient-to-r from-indigo-500 to-orange-400 hover:from-indigo-600 hover:to-orange-500 dark:bg-none dark:bg-[#10B981] dark:hover:bg-[#059669] shadow-sm transition-all"
            >
              Launch Workspace
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 pt-6 sm:pt-10 pb-12 space-y-20">
        {/* Opening Screen: Title on Left + Image on Right */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center pt-4 sm:pt-8 pb-6">
          {/* Left Column: Title + CTAs */}
          <div className="lg:col-span-6 lg:pr-4 lg:pt-4 text-left flex flex-col items-start space-y-8">
            <h1
              style={{ lineHeight: 1.08 }}
              className="text-3xl sm:text-5xl font-extrabold tracking-tight pb-2 bg-gradient-to-r from-[#1C1E21] via-indigo-800 to-indigo-500 dark:from-white dark:via-emerald-100 dark:to-[#10B981] bg-clip-text text-transparent"
            >
              Autonomous Multi-Agent Code Review and Automated Vulnerability Patching System
            </h1>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onLaunchWorkspace}
                className="px-6 py-3 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-indigo-500 to-orange-400 hover:from-indigo-600 hover:to-orange-500 dark:bg-none dark:bg-[#10B981] dark:hover:bg-[#059669] shadow-lg shadow-indigo-500/20 dark:shadow-emerald-950/40 transition-all"
              >
                Launch Workspace
              </button>

              <button
                type="button"
                onClick={() => setContactOpen(true)}
                className="px-6 py-3 rounded-xl text-sm font-semibold border border-[#EBE0E8] bg-[#FFFBF5] hover:bg-[#F5EEF6] text-[#1C1E21] dark:border-[#1A2830] dark:bg-[#0D151A] dark:hover:bg-[#132027] dark:text-slate-200 transition-colors"
              >
                Contact us
              </button>
            </div>
          </div>

          {/* Right Column: Title-Related Illustration */}
          <div className="lg:col-span-6">
            <div className="rounded-3xl border border-[#EBE0E8] dark:border-[#1A2830] bg-[#FFFBF5] dark:bg-[#0D151A] p-2.5 shadow-2xl overflow-hidden">
              <img
                src={heroBanner}
                alt="Autonomous Multi-Agent Code Review and Automated Vulnerability Patching System"
                className="w-full h-auto max-h-[460px] object-cover rounded-2xl"
              />
            </div>
          </div>
        </section>

        {/* Feature Sections in Order Under the Image */}
        {/* 1. How it works */}
        <section id="how-it-works" className="scroll-mt-24 space-y-5">
          <div className="text-center max-w-2xl mx-auto space-y-1.5">
            <h2 className="text-2xl font-bold text-[#1C1E21] dark:text-white">
              How it works
            </h2>
            <p className="text-sm text-[#1C1E21]/70 dark:text-slate-400">
              Deterministic 3-Node LangGraph StateGraph Pipeline with zero external LLMs
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {[
              {
                title: "1. Scanner Bot (AST/ML)",
                tag: "CWE-89, 95, 798, 78, 327",
                body: "Python AST & Semgrep rule scanning paired with an offline scikit-learn RandomForestClassifier that suppresses mock/test false positives.",
              },
              {
                title: "2. Patcher Bot (LibCST)",
                tag: "Lossless CST Rewrite",
                body: "Deterministically rewrites confirmed lines via LibCST PositionProvider, preserving comments, docstrings, and indentation up to 6,000+ lines.",
              },
              {
                title: "3. Verifier Bot (Docker)",
                tag: "patchguard-sandbox",
                body: "Executes functional and exploit pytest suites inside an isolated network-disabled Docker container with automatic retry routing.",
              },
            ].map((card) => (
              <div
                key={card.title}
                className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] p-5 shadow-sm"
              >
                <div className="flex items-center justify-between gap-2 mb-2">
                  <h3 className="text-sm font-bold text-[#1C1E21] dark:text-white">
                    {card.title}
                  </h3>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-[#F5EEF6] text-indigo-700 border border-[#EBE0E8] dark:bg-[#060B0E] dark:text-[#10B981] dark:border-[#1A2830]">
                    {card.tag}
                  </span>
                </div>
                <p className="text-xs leading-relaxed text-[#1C1E21]/75 dark:text-slate-300">
                  {card.body}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* 2. Use cases */}
        <section id="use-cases" className="scroll-mt-24 space-y-5">
          <div className="text-center max-w-2xl mx-auto space-y-1.5">
            <h2 className="text-2xl font-bold text-[#1C1E21] dark:text-white">
              Use cases
            </h2>
            <p className="text-sm text-[#1C1E21]/70 dark:text-slate-400">
              Validated across 2,000 to 6,000-line multi-service Python benchmarks
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {[
              {
                title: "E-Commerce & Banking",
                metric: "2,000 Lines • 15 Fixes",
                body: "Parameterizes customer account, cart checkout, and invoice lookup SQL queries (CWE-89) and moves hardcoded gateway keys to environment variables (CWE-798).",
              },
              {
                title: "Cloud & DevOps Portals",
                metric: "3,000–4,000 Lines • 45 Fixes",
                body: "Upgrades weak MD5/SHA1 token digests (CWE-327) to SHA-256 and secures shell=True / os.system() infrastructure commands via shlex.split() (CWE-78).",
              },
              {
                title: "FinTech & Auth Gateways",
                metric: "5,000–6,000 Lines • 65 Fixes",
                body: "Replaces unsafe eval() pricing/rule calculators with ast.literal_eval() (CWE-95) and hardens session validation and audit logging pipelines.",
              },
            ].map((item) => (
              <div
                key={item.title}
                className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] p-5 shadow-sm flex flex-col justify-between gap-4"
              >
                <div>
                  <div className="text-xs font-mono font-semibold text-indigo-600 dark:text-[#10B981] mb-1">
                    {item.metric}
                  </div>
                  <h3 className="text-sm font-bold text-[#1C1E21] dark:text-white mb-2">
                    {item.title}
                  </h3>
                  <p className="text-xs leading-relaxed text-[#1C1E21]/75 dark:text-slate-300">
                    {item.body}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={onTest6kBenchmark}
                  className="self-start text-xs font-semibold text-indigo-600 hover:text-indigo-700 dark:text-[#10B981] dark:hover:text-emerald-300 transition-colors"
                >
                  Open Benchmark in Workspace →
                </button>
              </div>
            ))}
          </div>
        </section>

        {/* 3. Features */}
        <section id="features" className="scroll-mt-24 space-y-5">
          <div className="text-center max-w-2xl mx-auto space-y-1.5">
            <h2 className="text-2xl font-bold text-[#1C1E21] dark:text-white">
              Features
            </h2>
            <p className="text-sm text-[#1C1E21]/70 dark:text-slate-400">
              Built for reproducible, auditable security engineering
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {[
              {
                title: "0% Hallucinations (Zero-LLM)",
                body: "Runs without OpenAI, Gemini, Anthropic, or external chat models—guaranteeing identical, deterministic patches on every run.",
              },
              {
                title: "Offline RandomForest ML Filter",
                body: "Scores findings using AST depth, taint flow, string entropy, and test/mock context to suppress non-exploitable false positives.",
              },
              {
                title: "Lossless LibCST Transformations",
                body: "Modifies only vulnerable AST/CST nodes while keeping every comment, docstring, blank line, and formatting intact.",
              },
              {
                title: "Isolated Docker Verification",
                body: "Runs exploit and functional pytest suites inside network-disabled patchguard-sandbox containers with automatic retry routing.",
              },
              {
                title: "Side-by-Side Diff, Copy & Export",
                body: "Inspect red/green diffs in Monaco DiffEditor, filter Vulnerability Summary by CWE or severity, copy code, or download .py files.",
              },
              {
                title: "MongoDB + Automatic SQLite Fallback",
                body: "Persists full scan history via pymongo AsyncMongoClient and automatically falls back to local SQLite when MongoDB is offline.",
              },
            ].map((feat) => (
              <div
                key={feat.title}
                className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] p-5 shadow-sm"
              >
                <h3 className="text-sm font-bold text-[#1C1E21] dark:text-white mb-2">
                  {feat.title}
                </h3>
                <p className="text-xs leading-relaxed text-[#1C1E21]/75 dark:text-slate-300">
                  {feat.body}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* 4. Pricing */}
        <section id="pricing" className="scroll-mt-24 space-y-5">
          <div className="text-center max-w-2xl mx-auto space-y-1.5">
            <h2 className="text-2xl font-bold text-[#1C1E21] dark:text-white">
              Pricing
            </h2>
            <p className="text-sm text-[#1C1E21]/70 dark:text-slate-400">
              Self-hosted, zero-API-cost deterministic architecture
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5 max-w-4xl mx-auto">
            <div className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] p-6 shadow-sm space-y-3">
              <div className="text-xs font-mono uppercase tracking-wider text-indigo-600 dark:text-[#10B981]">
                Local / Open Stack
              </div>
              <div className="text-2xl font-extrabold text-[#1C1E21] dark:text-white">
                $0{" "}
                <span className="text-xs font-normal text-[#1C1E21]/60 dark:text-slate-400">
                  / zero token fees
                </span>
              </div>
              <p className="text-xs leading-relaxed text-[#1C1E21]/75 dark:text-slate-300">
                Includes full AST + Semgrep scanning, offline RandomForest false-positive filtering, LibCST automated patching, and local/Docker pytest verification.
              </p>
              <button
                type="button"
                onClick={onLaunchWorkspace}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-white bg-gradient-to-r from-indigo-500 to-orange-400 dark:bg-none dark:bg-[#10B981]"
              >
                Launch Workspace
              </button>
            </div>

            <div className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] p-6 shadow-sm space-y-3">
              <div className="text-xs font-mono uppercase tracking-wider text-indigo-600 dark:text-[#10B981]">
                Enterprise CI/CD Ready
              </div>
              <div className="text-2xl font-extrabold text-[#1C1E21] dark:text-white">
                Custom{" "}
                <span className="text-xs font-normal text-[#1C1E21]/60 dark:text-slate-400">
                  / air-gapped
                </span>
              </div>
              <p className="text-xs leading-relaxed text-[#1C1E21]/75 dark:text-slate-300">
                Deploy behind strict corporate firewalls with MongoDB cluster persistence, custom CWE rulesets, and dedicated Docker sandbox runners.
              </p>
              <button
                type="button"
                onClick={() => setContactOpen(true)}
                className="px-4 py-2 rounded-xl text-xs font-semibold border border-[#EBE0E8] bg-[#F5EEF6] hover:bg-[#EBE0E8]/60 text-[#1C1E21] dark:border-[#1A2830] dark:bg-[#060B0E] dark:text-slate-200"
              >
                Contact us
              </button>
            </div>
          </div>
        </section>

        {/* 5. FAQ */}
        <section id="faq" className="scroll-mt-24 space-y-5">
          <div className="text-center max-w-2xl mx-auto space-y-1.5">
            <h2 className="text-2xl font-bold text-[#1C1E21] dark:text-white">
              FAQ
            </h2>
            <p className="text-sm text-[#1C1E21]/70 dark:text-slate-400">
              Frequently asked questions about PatchGuard AI
            </p>
          </div>

          <div className="max-w-4xl mx-auto space-y-3">
            {[
              {
                q: "Does PatchGuard AI call any external LLMs?",
                a: "No. External LLM APIs and chat models are strictly prohibited. All detection, ML false-positive filtering, and LibCST patching run locally and deterministically.",
              },
              {
                q: "What happens if Docker or MongoDB is offline?",
                a: "Verifier Bot automatically falls back to an isolated local pytest subprocess, and the database layer automatically falls back to local SQLite persistence.",
              },
              {
                q: "Will LibCST break my comments or formatting?",
                a: "No. LibCST preserves concrete syntax tree trivia including inline comments, docstrings, blank lines, and indentation across 6,000+ line files.",
              },
            ].map((item) => (
              <div
                key={item.q}
                className="rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] p-5 shadow-sm"
              >
                <h3 className="text-sm font-bold text-[#1C1E21] dark:text-white mb-1.5">
                  {item.q}
                </h3>
                <p className="text-xs leading-relaxed text-[#1C1E21]/75 dark:text-slate-300">
                  {item.a}
                </p>
              </div>
            ))}
          </div>
        </section>
      </main>

      {/* Contact Us Modal */}
      {contactOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="contact-modal-title"
          onClick={() => setContactOpen(false)}
        >
          <div
            className="max-w-md w-full rounded-2xl border border-[#EBE0E8] bg-[#FFFBF5] dark:border-[#1A2830] dark:bg-[#0D151A] p-6 shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h3
                id="contact-modal-title"
                className="text-base font-bold text-[#1C1E21] dark:text-white"
              >
                PatchGuard AI — Engineering Team
              </h3>
              <button
                type="button"
                onClick={() => setContactOpen(false)}
                className="px-2 py-1 rounded-lg text-xs font-semibold text-slate-500 hover:bg-[#F5EEF6] dark:hover:bg-[#132027]"
              >
                Close
              </button>
            </div>
            <p className="text-xs leading-relaxed text-[#1C1E21]/80 dark:text-slate-300">
              PatchGuard AI runs 100% locally with zero external LLM calls—using
              FastAPI, LangGraph StateGraph, Python AST + Semgrep, scikit-learn
              RandomForest, LibCST, and Docker Sandbox verification.
            </p>
            <div className="rounded-xl border border-[#EBE0E8] bg-[#F5EEF6] dark:border-[#1A2830] dark:bg-[#060B0E] p-3 text-xs font-mono space-y-1 text-[#1C1E21] dark:text-slate-200">
              <div>Backend API: http://localhost:8000</div>
              <div>Active DB: {dbLabel}</div>
              <div>Sandbox: patchguard-sandbox:latest</div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setContactOpen(false);
                  onLaunchWorkspace();
                }}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-white bg-gradient-to-r from-indigo-500 to-orange-400 dark:bg-none dark:bg-[#10B981]"
              >
                Open Workspace →
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
