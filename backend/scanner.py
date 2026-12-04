"""Deterministic static vulnerability scanner using Python AST, Semgrep rules, and ML filtering."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from backend.ml_filter import ml_classifier

RULES_PATH = Path(__file__).resolve().parent / "rules" / "python_security.yml"
_SEMGREP_SUPPORTED: bool | None = None

SECRET_NAME_PATTERN = re.compile(
    r"(password|passwd|pwd|secret|api_key|apikey|token|auth_token|access_key|private_key|client_secret|db_pass)",
    re.IGNORECASE,
)

SQL_EXEC_METHODS = frozenset({"execute", "executemany"})
SUBPROCESS_FUNCS = frozenset({"run", "Popen", "call", "check_output", "check_call"})
WEAK_HASH_ALGOS = frozenset({"md5", "sha1"})


def _is_dynamic_sql_expr(expr: ast.AST, tainted_vars: set[str]) -> bool:
    """Return True if an AST expression constructs a dynamic SQL string."""
    if isinstance(expr, ast.JoinedStr):
        return True
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Mod)):
        return True
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute):
        if expr.func.attr == "format":
            return True
    if isinstance(expr, ast.Name) and expr.id in tainted_vars:
        return True
    return False


class SecurityASTVisitor(ast.NodeVisitor):
    """AST visitor detecting SQLi, eval/exec, secrets, command injection, and weak crypto."""

    def __init__(self) -> None:
        self.findings: list[dict[str, Any]] = []
        self._tainted_sql_vars: set[str] = set()

    def _add_finding(
        self,
        *,
        rule_id: str,
        vuln_type: str,
        cwe_id: str,
        severity: str,
        node: ast.AST,
        symbol: str,
        message: str,
    ) -> None:
        self.findings.append(
            {
                "rule_id": rule_id,
                "type": vuln_type,
                "cwe_id": cwe_id,
                "severity": severity,
                "line": getattr(node, "lineno", 1),
                "col": getattr(node, "col_offset", 0),
                "symbol": symbol,
                "message": message,
                "engine": "ast",
            }
        )

    def _check_secret_assignment(
        self, target_name: str, value: ast.AST | None, node: ast.AST
    ) -> None:
        if value is None:
            return
        if not SECRET_NAME_PATTERN.search(target_name):
            return
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            if value.value.strip():
                self._add_finding(
                    rule_id="patchguard.python.hardcoded-secret",
                    vuln_type="hardcoded_secret",
                    cwe_id="CWE-798",
                    severity="MEDIUM",
                    node=node,
                    symbol=target_name,
                    message=(
                        f"Hardcoded secret detected in '{target_name}'. "
                        "Use os.environ.get() instead."
                    ),
                )

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            if isinstance(target, ast.Name):
                if _is_dynamic_sql_expr(node.value, self._tainted_sql_vars):
                    self._tainted_sql_vars.add(target.id)
                else:
                    self._tainted_sql_vars.discard(target.id)
                self._check_secret_assignment(target.id, node.value, node)
            elif isinstance(target, ast.Attribute):
                self._check_secret_assignment(target.attr, node.value, node)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if isinstance(node.target, ast.Name):
            if node.value and _is_dynamic_sql_expr(node.value, self._tainted_sql_vars):
                self._tainted_sql_vars.add(node.target.id)
            self._check_secret_assignment(node.target.id, node.value, node)
        elif isinstance(node.target, ast.Attribute):
            self._check_secret_assignment(node.target.attr, node.value, node)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        # 1. Detect SQL injection in cursor.execute(...) / executemany(...)
        if isinstance(node.func, ast.Attribute) and node.func.attr in SQL_EXEC_METHODS:
            sql_arg: ast.AST | None = None
            if node.args:
                sql_arg = node.args[0]
            else:
                for kw in node.keywords:
                    if kw.arg in {"sql", "query", "statement"}:
                        sql_arg = kw.value
                        break

            if sql_arg is not None and _is_dynamic_sql_expr(sql_arg, self._tainted_sql_vars):
                self._add_finding(
                    rule_id="patchguard.python.sqli-cursor-execute",
                    vuln_type="sql_injection",
                    cwe_id="CWE-89",
                    severity="HIGH",
                    node=node,
                    symbol=node.func.attr,
                    message=(
                        f"Potential SQL injection in {node.func.attr}() via dynamic string "
                        "construction. Use parameterized queries instead."
                    ),
                )

        # 2. Detect unsafe eval() / exec()
        func_name: str | None = None
        if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
            func_name = node.func.id
        elif (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "builtins"
            and node.func.attr in {"eval", "exec"}
        ):
            func_name = node.func.attr

        if func_name is not None:
            vuln_type = "unsafe_eval" if func_name == "eval" else "unsafe_exec"
            self._add_finding(
                rule_id="patchguard.python.unsafe-eval-exec",
                vuln_type=vuln_type,
                cwe_id="CWE-95",
                severity="HIGH",
                node=node,
                symbol=func_name,
                message=f"Unsafe dynamic execution via {func_name}().",
            )

        # 3. Detect OS Command Injection (CWE-78): subprocess.*(..., shell=True) & os.system(...)
        if (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "subprocess"
            and node.func.attr in SUBPROCESS_FUNCS
        ):
            has_shell_true = any(
                kw.arg == "shell"
                and isinstance(kw.value, ast.Constant)
                and kw.value.value is True
                for kw in node.keywords
            )
            if has_shell_true:
                self._add_finding(
                    rule_id="patchguard.python.command-injection",
                    vuln_type="command_injection",
                    cwe_id="CWE-78",
                    severity="HIGH",
                    node=node,
                    symbol=f"subprocess.{node.func.attr}",
                    message=(
                        f"OS command injection risk in subprocess.{node.func.attr}(shell=True). "
                        "Use shell=False with shlex.split()."
                    ),
                )

        if (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "os"
            and node.func.attr == "system"
        ):
            self._add_finding(
                rule_id="patchguard.python.command-injection",
                vuln_type="command_injection",
                cwe_id="CWE-78",
                severity="HIGH",
                node=node,
                symbol="os.system",
                message=(
                    "OS command injection risk via os.system(). "
                    "Use subprocess.run(shlex.split(...), shell=False) instead."
                ),
            )

        # 4. Detect Weak Cryptography (CWE-327): hashlib.md5 / hashlib.sha1 / hashlib.new("md5"|"sha1")
        if (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "hashlib"
        ):
            weak_algo: str | None = None
            if node.func.attr in WEAK_HASH_ALGOS:
                weak_algo = node.func.attr
            elif (
                node.func.attr == "new"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value.lower() in WEAK_HASH_ALGOS
            ):
                weak_algo = node.args[0].value.lower()

            if weak_algo is not None:
                self._add_finding(
                    rule_id="patchguard.python.weak-crypto-hash",
                    vuln_type="weak_crypto",
                    cwe_id="CWE-327",
                    severity="MEDIUM",
                    node=node,
                    symbol=f"hashlib.{weak_algo}",
                    message=(
                        f"Weak cryptographic hash algorithm '{weak_algo}' detected. "
                        "Use hashlib.sha256() instead."
                    ),
                )

        self.generic_visit(node)


def scan_with_ast(source_code: str) -> tuple[list[dict[str, Any]], str | None]:
    """Run deterministic Python AST security scan.

    Returns (findings, syntax_error_message).
    """
    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        return [], f"SyntaxError at line {exc.lineno}: {exc.msg}"

    visitor = SecurityASTVisitor()
    visitor.visit(tree)
    return visitor.findings, None


def _map_semgrep_cwe_to_type(cwe_id: str, check_id: str) -> str:
    if "89" in cwe_id or "sqli" in check_id:
        return "sql_injection"
    if "95" in cwe_id or "94" in cwe_id or "eval" in check_id:
        return "unsafe_eval"
    if "798" in cwe_id or "secret" in check_id:
        return "hardcoded_secret"
    if "78" in cwe_id or "command" in check_id:
        return "command_injection"
    if "327" in cwe_id or "crypto" in check_id or "hash" in check_id:
        return "weak_crypto"
    return "security_issue"


def scan_with_semgrep(source_code: str) -> tuple[list[dict[str, Any]], str]:
    """Invoke Semgrep CLI with bundled rules if installed and supported.

    Returns (findings, status_note).
    """
    global _SEMGREP_SUPPORTED
    if _SEMGREP_SUPPORTED is False:
        return [], "semgrep skipped (unsupported in current runtime); AST scanner active"

    semgrep_bin = shutil.which("semgrep")
    if not semgrep_bin or not RULES_PATH.exists():
        _SEMGREP_SUPPORTED = False
        return [], "semgrep CLI unavailable; AST scanner active"

    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", encoding="utf-8", delete=False
        ) as tmp_file:
            tmp_file.write(source_code)
            tmp_path = tmp_file.name

        env = os.environ.copy()
        env["SEMGREP_SEND_METRICS"] = "off"
        proc = subprocess.run(
            [
                semgrep_bin,
                "--json",
                "--quiet",
                "--metrics=off",
                "--disable-version-check",
                "--no-git-ignore",
                "--config",
                str(RULES_PATH),
                tmp_path,
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=5,
            check=False,
        )
        if proc.returncode not in (0, 1) or not proc.stdout.strip():
            _SEMGREP_SUPPORTED = False
            return [], f"semgrep exited with code {proc.returncode}; AST scanner active"

        payload = json.loads(proc.stdout)
        _SEMGREP_SUPPORTED = True
        results: list[dict[str, Any]] = []
        for item in payload.get("results", []):
            extra = item.get("extra", {})
            metadata = extra.get("metadata", {})
            cwe_id = str(metadata.get("cwe", "CWE-000"))
            check_id = str(item.get("check_id", "semgrep.rule"))
            start = item.get("start", {})
            results.append(
                {
                    "rule_id": check_id,
                    "type": _map_semgrep_cwe_to_type(cwe_id, check_id),
                    "cwe_id": cwe_id,
                    "severity": str(extra.get("severity", "WARNING")).upper(),
                    "line": int(start.get("line", 1)),
                    "col": int(start.get("col", 0)),
                    "symbol": check_id.rsplit(".", 1)[-1],
                    "message": str(extra.get("message", "Semgrep security finding")),
                    "engine": "semgrep",
                }
            )
        return results, f"semgrep scanned with {len(results)} finding(s)"
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        _SEMGREP_SUPPORTED = False
        return [], f"semgrep skipped ({type(exc).__name__}); AST scanner active"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def scan_code(
    source_code: str, filename: str = ""
) -> tuple[list[dict[str, Any]], list[str]]:
    """Run AST, Semgrep, and offline ML false-positive filtering.

    Returns (filtered_findings, logs).
    """
    logs: list[str] = []
    ast_findings, syntax_error = scan_with_ast(source_code)
    if syntax_error:
        logs.append(f"[scanner] {syntax_error}")
        return [
            {
                "rule_id": "patchguard.python.syntax-error",
                "type": "syntax_error",
                "cwe_id": "CWE-000",
                "severity": "HIGH",
                "line": 1,
                "col": 0,
                "symbol": "syntax",
                "message": syntax_error,
                "engine": "ast",
                "confidence_score": 1.0,
            }
        ], logs

    semgrep_findings, semgrep_note = scan_with_semgrep(source_code)
    logs.append(f"[scanner] AST found {len(ast_findings)} candidate(s); {semgrep_note}")

    merged: dict[tuple[int, str], dict[str, Any]] = {}
    for finding in ast_findings:
        key = (int(finding["line"]), str(finding["cwe_id"]))
        merged[key] = finding

    for finding in semgrep_findings:
        key = (int(finding["line"]), str(finding["cwe_id"]))
        if key not in merged:
            merged[key] = finding
        else:
            merged[key]["engine"] = "ast+semgrep"

    ordered = sorted(merged.values(), key=lambda f: (int(f["line"]), int(f["col"])))
    kept, _filtered, ml_logs = ml_classifier.filter_findings(
        source_code, ordered, filename=filename
    )
    logs.extend(ml_logs)
    return kept, logs
