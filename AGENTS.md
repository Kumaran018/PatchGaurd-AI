# AGENTS.md

## Project Overview
- **Project**: PatchGuard AI – Autonomous Multi-Agent Code Review and Automated Vulnerability Patching System.

## Strict Constraints
- **ZERO LLMs or External AI APIs**: Do not integrate, import, or call any Large Language Models or external AI APIs (no OpenAI, Gemini, Anthropic, or LangChain chat models).
- **Deterministic Execution**: All static code analysis, multi-agent orchestration, vulnerability detection, and automated code patching must be 100% deterministic.

## Tech Stack & Structure
- **Frontend (`frontend/`)**:
  - React + Vite + Tailwind CSS + Monaco Editor
- **Backend (`backend/`)**:
  - Python 3.11+
  - FastAPI
  - LangGraph (`StateGraph`) for deterministic multi-agent workflow orchestration
  - Semgrep / Python `ast` for vulnerability scanning and static analysis
  - LibCST for concrete syntax tree transformations and deterministic patching
  - Docker SDK for sandboxed execution/verification
  - Pytest for testing
- **Database**:
  - MongoDB via `pymongo` (`AsyncMongoClient`), with an automatic SQLite or in-memory fallback if MongoDB is offline.

## Verification Rules
- **Backend Changes**: Always run `pytest` (from `backend/` or targeting backend tests) and confirm all tests pass before completing a task.
- **Frontend Changes**: Always run `npm run build` (from `frontend/`) and confirm the build succeeds before completing a task.

