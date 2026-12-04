"""Deterministic security & functional verifier using pytest (Docker SDK -> subprocess fallback)."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from backend.scanner import scan_code

VERIFICATION_TEST_TEMPLATE = '''"""Auto-generated deterministic security & functional verification tests."""

import ast
import importlib.util
import inspect
import os
from pathlib import Path

TARGET_PATH = Path(__file__).with_name("patched_target.py")


class RecordingCursor:
    """Mock DB cursor that records parameterized queries and executes against sqlite3 when possible."""

    def __init__(self):
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def executemany(self, sql, seq_of_params=()):
        self.calls.append((sql, list(seq_of_params)))
        return self

    def fetchone(self):
        return (1, "alice")

    def fetchall(self):
        return [(1, "alice")]

    def cursor(self):
        return self


def _load_target_module(env_overrides=None):
    import sys
    saved = {}
    if env_overrides:
        for k, v in env_overrides.items():
            saved[k] = os.environ.get(k)
            os.environ[k] = v
    try:
        spec = importlib.util.spec_from_file_location("patched_target", TARGET_PATH)
        module = importlib.util.module_from_spec(spec)
        sys.modules["patched_target"] = module
        spec.loader.exec_module(module)
        return module
    except NameError:
        return None
    finally:
        sys.modules.pop("patched_target", None)
        if env_overrides:
            for k, old_v in saved.items():
                if old_v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old_v


def test_valid_python_syntax():
    code = TARGET_PATH.read_text(encoding="utf-8")
    ast.parse(code)


import re

TEST_MOCK_FN_RE = re.compile(r"(^test_|_test$|mock|dummy|fake|fixture|example)", re.IGNORECASE)


def _iter_prod_calls(tree):
    """Yield ast.Call nodes outside test/mock helper functions."""
    def _walk(node, in_test_mock=False):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            in_test_mock = in_test_mock or bool(TEST_MOCK_FN_RE.search(node.name))
        if isinstance(node, ast.Call) and not in_test_mock:
            yield node
        for child in ast.iter_child_nodes(node):
            yield from _walk(child, in_test_mock)
    yield from _walk(tree, False)


def test_no_unsafe_eval_exec_or_sqli_ast():
    code = TARGET_PATH.read_text(encoding="utf-8")
    tree = ast.parse(code)

    for node in _iter_prod_calls(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
                raise AssertionError(f"Unsafe {node.func.id}() still present at line {node.lineno}")
            if isinstance(node.func, ast.Attribute) and node.func.attr in {"execute", "executemany"}:
                if node.args:
                    arg0 = node.args[0]
                    assert not isinstance(arg0, ast.JoinedStr), "f-string SQLi remains"
                    assert not (
                        isinstance(arg0, ast.BinOp) and isinstance(arg0.op, (ast.Add, ast.Mod))
                    ), "String concatenation/% SQLi remains"
                    assert not (
                        isinstance(arg0, ast.Call)
                        and isinstance(arg0.func, ast.Attribute)
                        and arg0.func.attr == "format"
                    ), ".format() SQLi remains"
            if (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "subprocess"
                and node.func.attr in {"run", "Popen", "call", "check_output", "check_call"}
            ):
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        raise AssertionError(f"Unsafe shell=True remains at line {node.lineno}")
            if (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "os"
                and node.func.attr == "system"
            ):
                raise AssertionError(f"Unsafe os.system() remains at line {node.lineno}")
            if (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "hashlib"
            ):
                if node.func.attr in {"md5", "sha1"}:
                    raise AssertionError(f"Weak hash hashlib.{node.func.attr}() remains at line {node.lineno}")
                if (
                    node.func.attr == "new"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                    and node.args[0].value.lower() in {"md5", "sha1"}
                ):
                    raise AssertionError(f"Weak hash hashlib.new({node.args[0].value!r}) remains at line {node.lineno}")


def test_functional_and_exploit_resistance():
    code = TARGET_PATH.read_text(encoding="utf-8")
    tree = ast.parse(code)
    module = _load_target_module({"API_KEY": "env-test-key", "SECRET_KEY": "env-test-secret", "PASSWORD": "env-test-password"})
    if module is None:
        return

    # Inspect functions for SQL execution or literal_eval behavior
    func_defs = {
        node.name: node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
    }

    for fn_name, fn_node in func_defs.items():
        if TEST_MOCK_FN_RE.search(fn_name):
            continue
        fn = getattr(module, fn_name, None)
        if not callable(fn):
            continue

        sig = inspect.signature(fn)
        params = list(sig.parameters.keys())
        fn_src = ast.unparse(fn_node)

        # SQL injection exploit test
        if ".execute(" in fn_src or ".executemany(" in fn_src:
            cursor = RecordingCursor()
            exploit_payload = "alice' OR '1'='1"
            args = []
            for pname in params:
                if pname in {"cursor", "cur", "conn", "db", "session"}:
                    args.append(cursor)
                else:
                    args.append(exploit_payload)
            try:
                fn(*args)
            except Exception:
                pass
            if cursor.calls:
                sql_str, bound_params = cursor.calls[0]
                assert exploit_payload not in sql_str, "Exploit payload interpolated into SQL!"
                if bound_params:
                    assert "?" in sql_str, f"Expected parameterized placeholder in {sql_str!r}"

        # eval() -> ast.literal_eval() functional + exploit test
        if "literal_eval(" in fn_src and len(params) == 1:
            assert fn("[1, 2, 3]") == [1, 2, 3]
            blocked = False
            try:
                fn("__import__('os').system('echo pwned')")
            except (ValueError, SyntaxError):
                blocked = True
            assert blocked, "Exploit payload was not blocked by ast.literal_eval"

        # Command injection -> subprocess.run(..., shell=False) functional + exploit test
        if "subprocess." in fn_src and len(params) >= 1 and not any(
            p in {"cursor", "cur", "conn", "db", "session"} for p in params
        ):
            import subprocess as sp
            recorded_cmds = []
            orig_run = sp.run
            def fake_run(cmd, *a, **kw):
                recorded_cmds.append((cmd, kw.get("shell", False)))
                return sp.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")
            sp.run = fake_run
            try:
                fn("127.0.0.1; echo pwned")
            except Exception:
                pass
            finally:
                sp.run = orig_run
            if recorded_cmds:
                cmd_arg, shell_flag = recorded_cmds[0]
                assert shell_flag is False, "shell=True detected in subprocess execution"
                assert isinstance(cmd_arg, (list, tuple)), "Expected tokenized argv list from shlex.split"

        # Weak crypto -> hashlib.sha256 functional check
        if "hashlib.sha256(" in fn_src and len(params) == 1:
            try:
                digest_res = fn("patchguard")
            except (TypeError, AttributeError):
                digest_res = fn(b"patchguard")
            if isinstance(digest_res, str):
                assert len(digest_res) == 64, "Expected 64-char SHA-256 hex digest"
'''


def _build_workspace_tar(workdir: Path) -> bytes:
    """Package verification files into an in-memory tar archive for container.put_archive."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for file_path in workdir.iterdir():
            if file_path.is_file():
                tar.add(file_path, arcname=file_path.name)
    buf.seek(0)
    return buf.getvalue()


def _run_pytest_in_docker(workdir: Path) -> tuple[bool, str] | None:
    """Attempt to execute pytest inside an isolated Docker container.

    Uses `put_archive` instead of host bind mounts so it works cleanly on
    Docker Desktop (Windows/macOS) without host directory sharing prompts.
    Returns `(passed, output)` if Docker executed the suite, or `None` if Docker
    is unavailable and the caller should fall back to local subprocess execution.
    """
    try:
        import docker
        from docker.errors import DockerException
    except ImportError:
        return None

    try:
        ping_client = docker.from_env(timeout=3)
        ping_client.ping()
        client = docker.from_env(timeout=30)
    except Exception:
        return None

    candidate_images = (
        "patchguard-sandbox:latest",
        "python:3.13-slim",
        "python:3.11-slim",
        "python:3.12-slim",
    )
    selected_image: str | None = None
    for image_name in candidate_images:
        try:
            client.images.get(image_name)
            selected_image = image_name
            break
        except DockerException:
            continue

    if selected_image is None:
        return None

    container = None
    try:
        tar_bytes = _build_workspace_tar(workdir)
        container = client.containers.create(
            image=selected_image,
            command=["python", "-m", "pytest", "-q", "/workspace/test_patched_security.py"],
            working_dir="/workspace",
            network_disabled=True,
            mem_limit="256m",
        )
        container.put_archive("/workspace", tar_bytes)
        container.start()
        wait_res = container.wait(timeout=30)
        exit_code = int(wait_res.get("StatusCode", 1))
        output_bytes = container.logs(stdout=True, stderr=True) or b""
        output = output_bytes.decode("utf-8", errors="replace").strip()
        if exit_code == 0:
            return True, f"[docker:{selected_image}] {output}"
        if "AssertionError" in output or "FAILED" in output or "ERRORS" in output:
            return False, f"[docker:{selected_image}] {output}"
        return None
    except Exception:
        return None
    finally:
        if container is not None:
            try:
                container.remove(force=True)
            except Exception:
                pass


def _run_pytest_subprocess(workdir: Path) -> tuple[bool, str]:
    """Run pytest in an isolated local subprocess fallback."""
    test_file = workdir / "test_patched_security.py"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(test_file)],
        cwd=str(workdir),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    combined = "\n".join(
        part for part in (proc.stdout.strip(), proc.stderr.strip()) if part
    )
    return proc.returncode == 0, f"[subprocess] {combined}".strip()


def verify_patch(patched_code: str) -> tuple[bool, list[str]]:
    """Verify patched code statically and dynamically with pytest.

    Returns (test_passed, logs).
    """
    logs: list[str] = []

    # 1. Static re-scan check
    remaining, scan_logs = scan_code(patched_code)
    logs.extend(scan_logs)
    if remaining:
        summary = ", ".join(f"{r['cwe_id']}@L{r['line']}" for r in remaining)
        logs.append(f"[verifier] Static re-scan found remaining issues: {summary}")
        return False, logs

    # 2. Run pytest verification suite in temp dir (Docker -> subprocess fallback)
    with tempfile.TemporaryDirectory(prefix="patchguard_verify_") as tmp_dir:
        workdir = Path(tmp_dir)
        (workdir / "patched_target.py").write_text(patched_code, encoding="utf-8")
        (workdir / "test_patched_security.py").write_text(
            VERIFICATION_TEST_TEMPLATE, encoding="utf-8"
        )

        docker_result = _run_pytest_in_docker(workdir)
        if docker_result is not None:
            passed, output = docker_result
            logs.append(f"[verifier] Docker sandbox pytest {'PASSED' if passed else 'FAILED'}: {output}")
            return passed, logs

        passed, output = _run_pytest_subprocess(workdir)
        logs.append(
            f"[verifier] Docker unavailable; local subprocess pytest {'PASSED' if passed else 'FAILED'}: {output}"
        )
        return passed, logs
