# PatchGuard AI

**Autonomous Multi-Agent Code Review and Automated Vulnerability Patching System**

> **100% Deterministic • Zero External LLMs:** All static code analysis, false-positive filtering, concrete syntax tree (CST) patching, and sandbox verification run locally and deterministically without calling any Large Language Models or external AI APIs.

---

## Architecture

PatchGuard AI orchestrates a deterministic 3-node **LangGraph `StateGraph`** (`backend/graph.py`):

```text
START ──▶ scanner_node (AST/Semgrep + ML Filter)
              │
              ▼
          patcher_node (LibCST Rewrite) ◀────────┐
              │                                  │
              ▼                                  │ (test_passed == False
          verifier_node (Docker / Pytest) ───────┘  and retry_count < 3)
              │
              ▼ (test_passed == True or retry_count >= 3)
             END
```

1. **Scanner Bot (`backend/scanner.py` & `backend/ml_filter.py`)**
   - Scans Python code using Python `ast` visitors and Semgrep rules (`backend/rules/python_security.yml`).
   - Scores candidate findings with an offline `scikit-learn` `RandomForestClassifier` (`ast_depth`, `is_test_or_mock`, `has_user_input_taint`, `string_entropy`, `cwe_code`) to suppress mock/test false positives (`confidence_score < 0.45`) before patching.
2. **Patcher Bot (`backend/patcher.py`)**
   - Rewrites confirmed vulnerabilities using **LibCST** (`MetadataWrapper` + `PositionProvider`) while preserving comments, docstrings, blank lines, and indentation.
3. **Verifier Bot (`backend/verifier.py`)**
   - Runs static re-scans and auto-generated functional/exploit `pytest` suites inside an isolated, network-disabled **Docker** container (`patchguard-sandbox:latest` via `container.put_archive`), with an automatic local `subprocess` `pytest` fallback when Docker is unavailable.

---

## Supported Vulnerability Rules

| CWE ID | Vulnerability | Deterministic LibCST Patch |
|---|---|---|
| **CWE-89** | SQL Injection (`cursor.execute` concatenation, f-strings, `%`, `.format`) | Parameterized `?` query with bound tuple |
| **CWE-95** | Unsafe Code Execution (`eval()`, `exec()`) | `ast.literal_eval()` / `ValueError` guard |
| **CWE-798** | Hardcoded Secrets (`api_key`, `password`, `secret`, `token`, etc.) | `os.environ.get("<VAR>", "")` |
| **CWE-78** | OS Command Injection (`subprocess.*(..., shell=True)`, `os.system()`) | `subprocess.run(shlex.split(...), shell=False)` |
| **CWE-327** | Weak Cryptography (`hashlib.md5`, `hashlib.sha1`, `hashlib.new`) | `hashlib.sha256(...)` |

---

## Tech Stack

- **Frontend (`frontend/`):** React 18, Vite, Tailwind CSS, `@monaco-editor/react` (`Editor` & side-by-side `DiffEditor`), Warm Sand / Lavender light mode & Obsidian & Emerald dark mode switcher
- **Backend (`backend/`):** Python 3.11+, FastAPI, LangGraph (`StateGraph`), Python `ast` & Semgrep, `scikit-learn`, LibCST, Docker SDK, Pytest
- **Database (`backend/db.py`):** MongoDB via `pymongo` (`AsyncMongoClient`), with automatic local SQLite fallback when MongoDB is offline

---

## Project Structure

```text
.
├── AGENTS.md
├── package.json
├── backend/
│   ├── Dockerfile.sandbox
│   ├── package.json
│   ├── requirements.txt
│   ├── main.py              # FastAPI endpoints & CORS
│   ├── graph.py             # LangGraph StateGraph workflow
│   ├── scanner.py           # AST + Semgrep security scanner
│   ├── ml_filter.py         # Offline RandomForest false-positive classifier
│   ├── patcher.py           # LibCST deterministic CSTTransformer
│   ├── verifier.py          # Docker sandbox / subprocess pytest verifier
│   ├── db.py                # AsyncMongoClient + SQLite fallback
│   ├── rules/
│   │   └── python_security.yml
│   └── tests/
│       ├── test_pipeline.py
│       └── fixtures/        # 1,000 to 6,000-line enterprise benchmarks
└── frontend/
    ├── package.json
    ├── index.html
    ├── tailwind.config.js
    └── src/
        ├── App.jsx
        ├── api.js
        ├── samples.js
        └── components/
            ├── LandingPage.jsx
            ├── PipelineBar.jsx
            ├── DiffPanel.jsx
            ├── VulnerabilityTable.jsx
            ├── HistoryDrawer.jsx
            └── ThemeToggle.jsx
```

---

## Getting Started

### 1. Install Dependencies

```bash
# Backend dependencies
python -m pip install -r backend/requirements.txt

# Frontend dependencies
cd frontend
npm install
```

### 2. Optional: Build the Docker Verification Sandbox Image

```bash
docker build -t patchguard-sandbox:latest -f backend/Dockerfile.sandbox backend
```

*(If Docker is not running, Verifier Bot automatically falls back to an isolated local `pytest` subprocess.)*

### 3. Run Backend & Frontend Development Servers

In terminal 1 (`backend/`):
```bash
cd backend
npm run dev
# Runs FastAPI on http://127.0.0.1:8000
```

In terminal 2 (`frontend/`):
```bash
cd frontend
npm run dev
# Runs Vite UI on http://localhost:5173
```

---

## API Endpoints

- `GET /api/health` — Returns service health and active database backend (`mongodb` or `sqlite`)
- `POST /api/review` — Runs the compiled LangGraph workflow on `{ source_code, filename }`, persists the report, and returns `patched_code`, `vulnerabilities` (with ML `confidence_score`), `test_passed`, `retry_count`, and `agent_logs`
- `GET /api/history` — Fetches past scan reports ordered newest-first

---

## Testing & Verification

```bash
# Run backend unit, integration, and 1,000-6,000 line scaling benchmarks
python -m pytest backend/tests/test_pipeline.py -v -s

# Verify frontend production build
cd frontend
npm run build
```

### Verified Scaled Benchmark Suite

| Benchmark Fixture | Lines | Vulnerabilities Patched | False Positives Suppressed |
|---|---:|---:|---:|
| `enterprise_benchmark_1000.py` | 1,005 | 20 / 20 | 5 / 5 |
| `1_ecommerce_banking_2000.py` | 2,000 | 15 / 15 | 3 / 3 |
| `2_cloud_microservice_3000.py` | 3,000 | 20 / 20 | 4 / 4 |
| `3_devops_admin_portal_4000.py` | 4,000 | 25 / 25 | 5 / 5 |
| `4_fintech_pricing_engine_5000.py` | 5,000 | 30 / 30 | 6 / 6 |
| `5_auth_session_gateway_6000.py` | 6,000 | 35 / 35 | 7 / 7 |
