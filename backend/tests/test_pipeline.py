"""End-to-end deterministic tests for PatchGuard AI backend."""

from __future__ import annotations

import ast
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure workspace root is importable when running `pytest` from `backend/` or root
ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend import db as db_module
from backend import graph as graph_module
from backend import main as main_module
from backend.db import ReportDatabase

VULNERABLE_SNIPPET = """# User lookup and config parser
API_KEY = "sk-live-secret-999"

def get_user(cursor, username):
    # Vulnerable SQL query
    cursor.execute("SELECT * FROM users WHERE username = '" + username + "'")
    return cursor.fetchone()

def parse_payload(raw_data):
    # Unsafe eval usage
    return eval(raw_data)
"""


def test_full_scan_patch_verify_pipeline():
    result = graph_module.run_review(VULNERABLE_SNIPPET)

    cwe_by_line = {(v["line"], v["cwe_id"]) for v in result["vulnerabilities"]}
    assert (2, "CWE-798") in cwe_by_line
    assert (6, "CWE-89") in cwe_by_line
    assert (11, "CWE-95") in cwe_by_line

    patched = result["patched_code"]
    assert "# User lookup and config parser" in patched
    assert "# Vulnerable SQL query" in patched
    assert "# Unsafe eval usage" in patched
    assert "sk-live-secret-999" not in patched
    assert 'os.environ.get("API_KEY", "")' in patched or "os.environ.get('API_KEY', \"\")" in patched
    assert "ast.literal_eval(raw_data)" in patched
    assert "SELECT * FROM users WHERE username = ?" in patched
    assert "(username,)" in patched
    assert "import ast" in patched
    assert "import os" in patched

    assert result["test_passed"] is True
    assert result["retry_count"] == 0
    assert all(0.0 <= v["confidence_score"] <= 1.0 for v in result["vulnerabilities"])
    assert any("[scanner]" in log for log in result["agent_logs"])
    assert any("[ml-filter]" in log for log in result["agent_logs"])
    assert any("[patcher]" in log for log in result["agent_logs"])
    assert any("[verifier]" in log for log in result["agent_logs"])


def test_ml_classifier_filters_false_positives():
    mock_snippet = """def test_mock_auth():
    mock_password = "test"
    return mock_password
"""
    result = graph_module.run_review(mock_snippet, filename="test_auth.py")
    assert result["vulnerabilities"] == []
    assert result["patched_code"] == mock_snippet
    assert result["test_passed"] is True
    assert any("Filtered false positive" in log for log in result["agent_logs"])


def test_command_injection_and_weak_crypto_patch():
    snippet = """import hashlib
import os
import subprocess

def ping_host(host):
    return subprocess.run(f"ping -c 1 {host}", shell=True, check=False)

def list_dir(folder):
    os.system(f"ls {folder}")

def hash_pw(password):
    legacy = hashlib.sha1(password.encode()).hexdigest()
    return hashlib.md5(legacy.encode()).hexdigest()
"""
    result = graph_module.run_review(snippet, filename="ops_runner.py")
    cwe_ids = {v["cwe_id"] for v in result["vulnerabilities"]}
    assert "CWE-78" in cwe_ids
    assert "CWE-327" in cwe_ids

    patched = result["patched_code"]
    assert "shell=False" in patched
    assert "shell=True" not in patched
    assert "os.system" not in patched
    assert "shlex.split" in patched
    assert "import shlex" in patched
    assert "hashlib.md5" not in patched
    assert "hashlib.sha1" not in patched
    assert "hashlib.sha256" in patched
    assert result["test_passed"] is True


def test_sql_fstring_and_percent_formatting_patch():
    snippet = """def delete_and_fetch(cursor, item_id, item_name):
    cursor.execute(f"DELETE FROM items WHERE id = {item_id}")
    cursor.execute("SELECT * FROM items WHERE name = '%s'" % item_name)
    return cursor.fetchall()
"""
    result = graph_module.run_review(snippet)

    cwe_ids = {v["cwe_id"] for v in result["vulnerabilities"]}
    assert "CWE-89" in cwe_ids
    assert result["test_passed"] is True
    assert "DELETE FROM items WHERE id = ?" in result["patched_code"]
    assert "SELECT * FROM items WHERE name = ?" in result["patched_code"]


def test_clean_code_passthrough():
    clean_code = """import os

def add_numbers(a: int, b: int) -> int:
    return a + b
"""
    result = graph_module.run_review(clean_code)
    assert result["vulnerabilities"] == []
    assert result["patched_code"] == clean_code
    assert result["test_passed"] is True
    assert result["retry_count"] == 0


def test_retry_loop_stops_at_max_retries(monkeypatch):
    calls = {"count": 0}

    def fake_verify(_code: str):
        calls["count"] += 1
        return False, ["[verifier] simulated failure"]

    monkeypatch.setattr(graph_module, "verify_patch", fake_verify)

    result = graph_module.run_review("x = 1\n")
    assert result["test_passed"] is False
    assert result["retry_count"] == 3
    assert calls["count"] == 3


def test_api_review_and_history_with_sqlite_fallback(tmp_path, monkeypatch):
    isolated_db = ReportDatabase(
        mongodb_uri="mongodb://127.0.0.1:59999",
        db_name="patchguard_test",
        sqlite_path=tmp_path / "test_history.db",
    )
    monkeypatch.setattr(db_module, "db", isolated_db)
    monkeypatch.setattr(main_module, "db", isolated_db)

    with TestClient(main_module.app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["database"] == "sqlite"

        review_resp = client.post(
            "/api/review",
            json={"source_code": VULNERABLE_SNIPPET, "filename": "vuln_app.py"},
        )
        assert review_resp.status_code == 200
        body = review_resp.json()
        assert body["filename"] == "vuln_app.py"
        assert body["test_passed"] is True
        assert body["storage_backend"] == "sqlite"
        assert len(body["vulnerabilities"]) == 3

        history_resp = client.get("/api/history")
        assert history_resp.status_code == 200
        history = history_resp.json()
        assert len(history) == 1
        assert history[0]["id"] == body["id"]


def test_zero_llm_constraint():
    banned_modules = {
        "openai",
        "anthropic",
        "google.generativeai",
        "google.genai",
        "langchain_openai",
        "langchain_anthropic",
        "langchain_google_genai",
    }
    backend_dir = ROOT_DIR / "backend"
    for py_file in backend_dir.rglob("*.py"):
        if py_file.name == "test_pipeline.py":
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in banned_modules, (
                        f"Banned LLM import '{alias.name}' found in {py_file}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in banned_modules, (
                    f"Banned LLM import '{node.module}' found in {py_file}"
                )


def test_enterprise_1000_line_benchmark():
    fixture_path = (
        ROOT_DIR / "backend" / "tests" / "fixtures" / "enterprise_benchmark_1000.py"
    )
    source = fixture_path.read_text(encoding="utf-8")
    line_count = len(source.splitlines())
    assert 950 <= line_count <= 1100

    started = time.perf_counter()
    result = graph_module.run_review(source, filename="enterprise_benchmark_1000.py")
    elapsed_sec = time.perf_counter() - started

    vulns = result["vulnerabilities"]
    cwe_counts: dict[str, int] = {}
    for item in vulns:
        cwe = item["cwe_id"]
        cwe_counts[cwe] = cwe_counts.get(cwe, 0) + 1

    assert len(vulns) == 20, f"Expected 20 real vulnerabilities, got {len(vulns)}: {cwe_counts}"
    assert cwe_counts == {
        "CWE-798": 4,
        "CWE-89": 4,
        "CWE-95": 4,
        "CWE-78": 4,
        "CWE-327": 4,
    }

    first_patcher_idx = next(
        idx for idx, log in enumerate(result["agent_logs"]) if log.startswith("[patcher]")
    )
    filtered_logs = [
        log
        for log in result["agent_logs"][:first_patcher_idx]
        if "Filtered false positive" in log
    ]
    assert len(filtered_logs) == 5, f"Expected 5 suppressed false positives, got {filtered_logs}"

    patched = result["patched_code"]
    # Real secrets removed
    assert "prod-jwt-signing-key-9f8e7d6c5b4a" not in patched
    assert "oauth-client-secret-x7y8z9w0q1r2" not in patched
    assert "sk_live_enterprise_51N9x8Q2mK7pL4" not in patched
    assert "AKIA_ENTERPRISE_STORAGE_KEY_9911" not in patched

    # Safe mock fixtures preserved untouched
    assert 'mock_api_key = "test"' in patched
    assert 'dummy_password = "dummy"' in patched
    assert 'hashlib.md5(b"abc").hexdigest()' in patched
    assert 'eval("1 + 1")' in patched
    assert 'subprocess.run("echo ok", shell=True)' in patched

    # Comments & formatting preserved across large file
    assert "# Service 1: Authentication & RBAC Module" in patched
    assert "# Service 5: Analytics, Metrics & Rule Engine Module" in patched
    assert "shlex.split" in patched
    assert "hashlib.sha256" in patched
    assert "ast.literal_eval" in patched
    assert result["test_passed"] is True
    assert result["retry_count"] == 0
    print(
        f"\n[BENCHMARK] lines={line_count}, detected={len(vulns)}/20, "
        f"suppressed_fp={len(filtered_logs)}/5, elapsed={elapsed_sec:.3f}s"
    )


@pytest.mark.parametrize(
    ("filename", "expected_lines", "expected_vulns", "expected_fp"),
    [
        ("1_ecommerce_banking_2000.py", 2000, 15, 3),
        ("2_cloud_microservice_3000.py", 3000, 20, 4),
        ("3_devops_admin_portal_4000.py", 4000, 25, 5),
        ("4_fintech_pricing_engine_5000.py", 5000, 30, 6),
        ("5_auth_session_gateway_6000.py", 6000, 35, 7),
    ],
)
def test_scaled_enterprise_benchmarks(
    filename: str, expected_lines: int, expected_vulns: int, expected_fp: int
):
    fixture_path = ROOT_DIR / "backend" / "tests" / "fixtures" / filename
    source = fixture_path.read_text(encoding="utf-8")
    line_count = len(source.splitlines())
    assert line_count == expected_lines

    started = time.perf_counter()
    result = graph_module.run_review(source, filename=filename)
    elapsed_sec = time.perf_counter() - started

    vulns = result["vulnerabilities"]
    assert len(vulns) == expected_vulns, (
        f"{filename}: expected {expected_vulns} vulnerabilities, got {len(vulns)}"
    )

    first_patcher_idx = next(
        idx for idx, log in enumerate(result["agent_logs"]) if log.startswith("[patcher]")
    )
    filtered_logs = [
        log
        for log in result["agent_logs"][:first_patcher_idx]
        if "Filtered false positive" in log
    ]
    assert len(filtered_logs) == expected_fp, (
        f"{filename}: expected {expected_fp} filtered FPs, got {filtered_logs}"
    )

    assert result["test_passed"] is True
    assert result["retry_count"] == 0
    print(
        f"\n[SCALING] {filename}: lines={line_count}, vulns={len(vulns)}/{expected_vulns}, "
        f"suppressed_fp={len(filtered_logs)}/{expected_fp}, elapsed={elapsed_sec:.3f}s"
    )

