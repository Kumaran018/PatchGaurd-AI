"""Offline deterministic RandomForest false-positive classifier for PatchGuard AI."""

from __future__ import annotations

import ast
import math
import re
from typing import Any

from sklearn.ensemble import RandomForestClassifier

CONFIDENCE_THRESHOLD = 0.45

TEST_MOCK_PATTERN = re.compile(
    r"(^test_|_test$|mock|dummy|fake|fixture|placeholder|example)",
    re.IGNORECASE,
)

TAINT_IDENT_PATTERN = re.compile(
    r"(request|input|argv|params|user|username|cmd|command|query|raw|data|payload|expr|sku|item_id)",
    re.IGNORECASE,
)

IGNORED_PARAMS = frozenset({"self", "cls", "cursor", "cur", "conn", "db", "session"})


def shannon_entropy(text: str) -> float:
    """Compute Shannon entropy (bits per character) of a string."""
    if not text:
        return 0.0
    counts: dict[str, int] = {}
    for ch in text:
        counts[ch] = counts.get(ch, 0) + 1
    length = len(text)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _parse_cwe_number(cwe_id: str) -> float:
    match = re.search(r"(\d+)", str(cwe_id))
    return float(match.group(1)) if match else 0.0


def _build_training_dataset() -> tuple[list[list[float]], list[int]]:
    """Deterministic labeled dataset of code-context features -> true positive (1) / false positive (0).

    Feature vector:
    [ast_depth, is_test_or_mock, has_user_input_taint, string_entropy, cwe_code]
    """
    samples: list[tuple[list[float], int]] = [
        # --- CWE-89 (SQL Injection) ---
        ([2.0, 0.0, 1.0, 3.6, 89.0], 1),
        ([3.0, 0.0, 1.0, 3.2, 89.0], 1),
        ([1.0, 0.0, 1.0, 3.4, 89.0], 1),
        ([2.0, 0.0, 0.0, 3.5, 89.0], 1),
        ([2.0, 1.0, 0.0, 2.2, 89.0], 0),
        ([3.0, 1.0, 0.0, 2.5, 89.0], 0),
        ([2.0, 1.0, 1.0, 2.8, 89.0], 0),
        # --- CWE-95 (Unsafe eval/exec) ---
        ([2.0, 0.0, 1.0, 0.0, 95.0], 1),
        ([2.0, 0.0, 1.0, 2.5, 95.0], 1),
        ([1.0, 0.0, 1.0, 0.0, 95.0], 1),
        ([3.0, 0.0, 0.0, 2.0, 95.0], 1),
        ([2.0, 1.0, 0.0, 1.5, 95.0], 0),
        ([3.0, 1.0, 0.0, 2.0, 95.0], 0),
        ([2.0, 1.0, 1.0, 1.8, 95.0], 0),
        # --- CWE-798 (Hardcoded Secrets) ---
        ([1.0, 0.0, 0.0, 3.9, 798.0], 1),
        ([1.0, 0.0, 0.0, 3.4, 798.0], 1),
        ([2.0, 0.0, 0.0, 4.1, 798.0], 1),
        ([1.0, 0.0, 0.0, 3.1, 798.0], 1),
        ([1.0, 1.0, 0.0, 1.8, 798.0], 0),
        ([2.0, 1.0, 0.0, 2.0, 798.0], 0),
        ([2.0, 1.0, 0.0, 2.4, 798.0], 0),
        ([1.0, 0.0, 0.0, 1.5, 798.0], 0),
        # --- CWE-78 (OS Command Injection) ---
        ([2.0, 0.0, 1.0, 2.8, 78.0], 1),
        ([2.0, 0.0, 1.0, 0.0, 78.0], 1),
        ([3.0, 0.0, 1.0, 3.1, 78.0], 1),
        ([2.0, 0.0, 0.0, 2.6, 78.0], 1),
        ([2.0, 1.0, 0.0, 1.9, 78.0], 0),
        ([3.0, 1.0, 0.0, 2.1, 78.0], 0),
        ([2.0, 1.0, 1.0, 2.0, 78.0], 0),
        # --- CWE-327 (Weak Cryptography: MD5/SHA1) ---
        ([2.0, 0.0, 1.0, 0.0, 327.0], 1),
        ([2.0, 0.0, 1.0, 2.5, 327.0], 1),
        ([1.0, 0.0, 0.0, 2.8, 327.0], 1),
        ([2.0, 0.0, 0.0, 0.0, 327.0], 1),
        ([2.0, 1.0, 0.0, 1.8, 327.0], 0),
        ([3.0, 1.0, 0.0, 2.2, 327.0], 0),
        ([2.0, 1.0, 1.0, 2.0, 327.0], 0),
    ]
    X = [row[0] for row in samples]
    y = [row[1] for row in samples]
    return X, y


class FalsePositiveClassifier:
    """Offline RandomForestClassifier estimating vulnerability true-positive confidence."""

    def __init__(self, threshold: float = CONFIDENCE_THRESHOLD) -> None:
        self.threshold = threshold
        X, y = _build_training_dataset()
        self.model = RandomForestClassifier(n_estimators=50, random_state=42)
        self.model.fit(X, y)

    def extract_features(
        self,
        source_code: str,
        finding: dict[str, Any],
        filename: str = "",
        tree: ast.AST | None = None,
    ) -> list[float]:
        """Extract deterministic [ast_depth, is_test_or_mock, has_taint, entropy, cwe] features."""
        target_line = int(finding.get("line", 1))
        symbol = str(finding.get("symbol", ""))
        cwe_num = _parse_cwe_number(str(finding.get("cwe_id", "CWE-0")))

        if tree is None:
            try:
                tree = ast.parse(source_code)
            except SyntaxError:
                return [1.0, 0.0, 0.0, 0.0, cwe_num]

        ast_depth = 1.0
        enclosing_fn_name = ""
        enclosing_params: set[str] = set()
        line_strings: list[str] = []
        line_names: set[str] = set()
        has_dynamic_expr = False

        def _walk(node: ast.AST, depth: int, fn_name: str, fn_params: set[str]) -> None:
            nonlocal ast_depth, enclosing_fn_name, enclosing_params, has_dynamic_expr

            current_fn = fn_name
            current_params = fn_params
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                current_fn = node.name
                current_params = {
                    arg.arg for arg in node.args.args if arg.arg not in IGNORED_PARAMS
                }

            lineno = getattr(node, "lineno", None)
            if lineno == target_line:
                if float(depth) > ast_depth:
                    ast_depth = float(depth)
                if current_fn:
                    enclosing_fn_name = current_fn
                    enclosing_params = set(current_params)

                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    line_strings.append(node.value)
                elif isinstance(node, ast.Name):
                    line_names.add(node.id)
                elif isinstance(node, ast.JoinedStr):
                    has_dynamic_expr = True
                elif isinstance(node, ast.BinOp) and isinstance(
                    node.op, (ast.Add, ast.Mod)
                ):
                    has_dynamic_expr = True
                elif (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "format"
                ):
                    has_dynamic_expr = True

            for child in ast.iter_child_nodes(node):
                _walk(child, depth + 1, current_fn, current_params)

        _walk(tree, 0, "", set())

        # Determine test/mock context from filename, function name, symbol, or literal value
        is_test_context = bool(
            (filename and TEST_MOCK_PATTERN.search(filename))
            or (enclosing_fn_name and TEST_MOCK_PATTERN.search(enclosing_fn_name))
            or (symbol and TEST_MOCK_PATTERN.search(symbol))
            or any(
                val.strip().lower() in {"test", "dummy", "mock", "example", "changeme", "placeholder"}
                for val in line_strings
            )
        )
        is_test_or_mock = 1.0 if is_test_context else 0.0

        # Determine user-input taint flow
        has_taint = bool(
            has_dynamic_expr
            or (line_names & enclosing_params)
            or any(TAINT_IDENT_PATTERN.search(name) for name in line_names)
        )
        has_user_input_taint = 1.0 if has_taint else 0.0

        max_entropy = max((shannon_entropy(s) for s in line_strings), default=0.0)

        return [
            ast_depth,
            is_test_or_mock,
            has_user_input_taint,
            round(max_entropy, 4),
            cwe_num,
        ]

    def score_finding(
        self,
        source_code: str,
        finding: dict[str, Any],
        filename: str = "",
        tree: ast.AST | None = None,
    ) -> float:
        """Return deterministic confidence score in [0.0, 1.0]."""
        features = self.extract_features(source_code, finding, filename=filename, tree=tree)
        proba = self.model.predict_proba([features])[0]
        # Index 1 corresponds to true-positive class (1)
        return round(float(proba[1]), 4)

    def filter_findings(
        self,
        source_code: str,
        findings: list[dict[str, Any]],
        filename: str = "",
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
        """Score findings and separate real vulnerabilities from low-confidence false positives.

        Returns (kept_findings, filtered_false_positives, logs).
        """
        if not findings:
            return [], [], []

        try:
            tree: ast.AST | None = ast.parse(source_code)
        except SyntaxError:
            tree = None

        kept: list[dict[str, Any]] = []
        filtered: list[dict[str, Any]] = []
        logs: list[str] = []

        for item in findings:
            enriched = dict(item)
            score = self.score_finding(source_code, enriched, filename=filename, tree=tree)
            enriched["confidence_score"] = score
            if score >= self.threshold:
                kept.append(enriched)
                logs.append(
                    f"[ml-filter] Kept {enriched['cwe_id']}@L{enriched['line']} "
                    f"(confidence={score:.2f} >= {self.threshold:.2f})"
                )
            else:
                filtered.append(enriched)
                logs.append(
                    f"[ml-filter] Filtered false positive {enriched['cwe_id']}@L{enriched['line']} "
                    f"(confidence={score:.2f} < {self.threshold:.2f})"
                )

        return kept, filtered, logs


ml_classifier = FalsePositiveClassifier()

