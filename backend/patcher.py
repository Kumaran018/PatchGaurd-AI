"""Deterministic vulnerability patcher built on LibCST."""

from __future__ import annotations

import ast as py_ast
import re
from typing import Any

import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider

SECRET_NAME_PATTERN = re.compile(
    r"(password|passwd|pwd|secret|api_key|apikey|token|auth_token|access_key|private_key|client_secret|db_pass)",
    re.IGNORECASE,
)

SQL_EXEC_METHODS = frozenset({"execute", "executemany"})
SUBPROCESS_FUNCS = frozenset({"run", "Popen", "call", "check_output", "check_call"})
WEAK_HASH_ALGOS = frozenset({"md5", "sha1"})


def _extract_string_literal(node: cst.BaseExpression) -> str | None:
    """Safely evaluate a LibCST string literal node into a Python str."""
    if isinstance(node, (cst.SimpleString, cst.ConcatenatedString)):
        try:
            code = cst.Module(body=[]).code_for_node(node)
            val = py_ast.literal_eval(code)
            if isinstance(val, str):
                return val
        except (SyntaxError, ValueError):
            return None
    return None


def _flatten_plus_chain(expr: cst.BaseExpression) -> list[cst.BaseExpression]:
    """Flatten nested `a + b + c` binary addition expressions left-to-right."""
    if isinstance(expr, cst.BinaryOperation) and isinstance(expr.operator, cst.Add):
        return _flatten_plus_chain(expr.left) + _flatten_plus_chain(expr.right)
    return [expr]


def _build_parameterized_from_parts(
    parts: list[tuple[bool, str | cst.BaseExpression]],
) -> tuple[str, list[cst.BaseExpression]] | None:
    """Convert ordered `(is_literal, value)` parts into `(sql_template, params)`."""
    sql_chunks: list[str] = []
    params: list[cst.BaseExpression] = []

    idx = 0
    while idx < len(parts):
        is_lit, val = parts[idx]
        if is_lit:
            assert isinstance(val, str)
            sql_chunks.append(val)
            idx += 1
            continue

        assert isinstance(val, cst.BaseExpression)
        prev_chunk = sql_chunks[-1] if sql_chunks else ""
        next_is_lit = idx + 1 < len(parts) and parts[idx + 1][0]
        next_chunk = str(parts[idx + 1][1]) if next_is_lit else ""

        stripped_next = False
        for quote in ("'", '"'):
            if prev_chunk.endswith(quote) and next_chunk.startswith(quote):
                sql_chunks[-1] = prev_chunk[:-1]
                parts[idx + 1] = (True, next_chunk[1:])
                stripped_next = True
                break

        sql_chunks.append("?")
        params.append(val)
        idx += 1
        if stripped_next and parts[idx][1] == "":
            idx += 1

    if not params:
        return None
    return "".join(sql_chunks), params


def _rewrite_sql_expression(
    expr: cst.BaseExpression,
    tainted_sql_exprs: dict[str, cst.BaseExpression],
) -> tuple[str, list[cst.BaseExpression]] | None:
    """Attempt to convert a dynamic SQL expression into `(sql, params)`."""
    if isinstance(expr, cst.Name) and expr.value in tainted_sql_exprs:
        expr = tainted_sql_exprs[expr.value]

    if isinstance(expr, cst.BinaryOperation) and isinstance(expr.operator, cst.Add):
        chain = _flatten_plus_chain(expr)
        parts: list[tuple[bool, str | cst.BaseExpression]] = []
        for item in chain:
            lit = _extract_string_literal(item)
            if lit is not None:
                parts.append((True, lit))
            else:
                parts.append((False, item))
        return _build_parameterized_from_parts(parts)

    if isinstance(expr, cst.FormattedString):
        parts = []
        for part in expr.parts:
            if isinstance(part, cst.FormattedStringText):
                parts.append((True, part.value))
            elif isinstance(part, cst.FormattedStringExpression):
                parts.append((False, part.expression))
        return _build_parameterized_from_parts(parts)

    if isinstance(expr, cst.BinaryOperation) and isinstance(expr.operator, cst.Modulo):
        template = _extract_string_literal(expr.left)
        if template is not None:
            placeholder_re = re.compile(r"(['\"]?)%(?:\([^)]+\))?[srdfi]\1")
            matches = list(placeholder_re.finditer(template))
            if matches:
                cleaned = placeholder_re.sub("?", template)
                if isinstance(expr.right, cst.Tuple):
                    params = [el.value for el in expr.right.elements]
                else:
                    params = [expr.right]
                if len(params) == len(matches):
                    return cleaned, params

    if (
        isinstance(expr, cst.Call)
        and isinstance(expr.func, cst.Attribute)
        and expr.func.attr.value == "format"
    ):
        template = _extract_string_literal(expr.func.value)
        if template is not None:
            placeholder_re = re.compile(r"(['\"]?)\{[^{}]*\}\1")
            matches = list(placeholder_re.finditer(template))
            if matches and expr.args:
                cleaned = placeholder_re.sub("?", template)
                params = [arg.value for arg in expr.args]
                if len(params) == len(matches):
                    return cleaned, params

    return None


def _make_string_node(text: str) -> cst.SimpleString:
    """Create a properly escaped LibCST SimpleString node."""
    return cst.SimpleString(repr(text))


def _is_shlex_split_call(expr: cst.BaseExpression) -> bool:
    return (
        isinstance(expr, cst.Call)
        and isinstance(expr.func, cst.Attribute)
        and isinstance(expr.func.value, cst.Name)
        and expr.func.value.value == "shlex"
        and expr.func.attr.value == "split"
    )


def _wrap_in_shlex_split(expr: cst.BaseExpression) -> cst.BaseExpression:
    if isinstance(expr, (cst.List, cst.Tuple)) or _is_shlex_split_call(expr):
        return expr
    return cst.Call(
        func=cst.Attribute(value=cst.Name("shlex"), attr=cst.Name("split")),
        args=[cst.Arg(value=expr)],
    )


class SecurityCSTTransformer(cst.CSTTransformer):
    """LibCST transformer that deterministically patches Python vulnerabilities."""

    METADATA_DEPENDENCIES = (PositionProvider,)

    def __init__(
        self,
        allowed_cwes: set[str] | None = None,
        allowed_targets: set[tuple[int, str]] | None = None,
    ) -> None:
        super().__init__()
        self.allowed_cwes = allowed_cwes
        self.allowed_targets = allowed_targets
        self.needs_ast_import = False
        self.needs_os_import = False
        self.needs_shlex_import = False
        self.needs_subprocess_import = False
        self.has_ast_import = False
        self.has_os_import = False
        self.has_shlex_import = False
        self.has_subprocess_import = False
        self.applied_patches: list[str] = []
        self._tainted_sql_exprs: dict[str, cst.BaseExpression] = {}

    def _is_cwe_allowed(
        self, cwe_id: str, node: cst.CSTNode | None = None
    ) -> bool:
        if self.allowed_cwes is not None and cwe_id not in self.allowed_cwes:
            return False
        if self.allowed_targets is not None and node is not None:
            try:
                pos = self.get_metadata(PositionProvider, node)
                return (pos.start.line, cwe_id) in self.allowed_targets
            except KeyError:
                return False
        return True

    def visit_Import(self, node: cst.Import) -> None:
        for alias in node.names:
            if isinstance(alias.name, cst.Name):
                name = alias.name.value
                if name == "ast":
                    self.has_ast_import = True
                elif name == "os":
                    self.has_os_import = True
                elif name == "shlex":
                    self.has_shlex_import = True
                elif name == "subprocess":
                    self.has_subprocess_import = True

    def leave_Assign(
        self, original_node: cst.Assign, updated_node: cst.Assign
    ) -> cst.Assign:
        if len(updated_node.targets) == 1:
            target = updated_node.targets[0].target
            if isinstance(target, cst.Name):
                if _rewrite_sql_expression(updated_node.value, self._tainted_sql_exprs):
                    self._tainted_sql_exprs[target.value] = updated_node.value
                else:
                    self._tainted_sql_exprs.pop(target.value, None)

        if self._is_cwe_allowed("CWE-798", original_node) and len(updated_node.targets) == 1:
            target = updated_node.targets[0].target
            target_name: str | None = None
            if isinstance(target, cst.Name):
                target_name = target.value
            elif isinstance(target, cst.Attribute):
                target_name = target.attr.value

            if target_name and SECRET_NAME_PATTERN.search(target_name):
                lit = _extract_string_literal(updated_node.value)
                if lit is not None and lit.strip():
                    env_name = target_name.upper()
                    self.needs_os_import = True
                    self.applied_patches.append(
                        f"Replaced hardcoded secret '{target_name}' with os.environ.get('{env_name}', '')"
                    )
                    replacement = cst.Call(
                        func=cst.Attribute(
                            value=cst.Attribute(
                                value=cst.Name("os"), attr=cst.Name("environ")
                            ),
                            attr=cst.Name("get"),
                        ),
                        args=[
                            cst.Arg(value=_make_string_node(env_name)),
                            cst.Arg(value=cst.SimpleString('""')),
                        ],
                    )
                    return updated_node.with_changes(value=replacement)

        return updated_node

    def leave_AnnAssign(
        self, original_node: cst.AnnAssign, updated_node: cst.AnnAssign
    ) -> cst.AnnAssign:
        if updated_node.value is None or not self._is_cwe_allowed("CWE-798", original_node):
            return updated_node

        target_name: str | None = None
        if isinstance(updated_node.target, cst.Name):
            target_name = updated_node.target.value
        elif isinstance(updated_node.target, cst.Attribute):
            target_name = updated_node.target.attr.value

        if target_name and SECRET_NAME_PATTERN.search(target_name):
            lit = _extract_string_literal(updated_node.value)
            if lit is not None and lit.strip():
                env_name = target_name.upper()
                self.needs_os_import = True
                self.applied_patches.append(
                    f"Replaced hardcoded secret '{target_name}' with os.environ.get('{env_name}', '')"
                )
                replacement = cst.Call(
                    func=cst.Attribute(
                        value=cst.Attribute(
                            value=cst.Name("os"), attr=cst.Name("environ")
                        ),
                        attr=cst.Name("get"),
                    ),
                    args=[
                        cst.Arg(value=_make_string_node(env_name)),
                        cst.Arg(value=cst.SimpleString('""')),
                    ],
                )
                return updated_node.with_changes(value=replacement)

        return updated_node

    def leave_Expr(
        self, original_node: cst.Expr, updated_node: cst.Expr
    ) -> cst.BaseSmallStatement:
        if not self._is_cwe_allowed("CWE-95", original_node):
            return updated_node

        val = updated_node.value
        is_exec = isinstance(val, cst.Call) and (
            (isinstance(val.func, cst.Name) and val.func.value == "exec")
            or (
                isinstance(val.func, cst.Attribute)
                and isinstance(val.func.value, cst.Name)
                and val.func.value.value == "builtins"
                and val.func.attr.value == "exec"
            )
        )
        if is_exec:
            self.applied_patches.append("Neutralized unsafe exec() call with ValueError")
            return cst.Raise(
                exc=cst.Call(
                    func=cst.Name("ValueError"),
                    args=[
                        cst.Arg(
                            value=_make_string_node(
                                "Unsafe exec() call removed by PatchGuard"
                            )
                        )
                    ],
                )
            )
        return updated_node

    def leave_Call(
        self, original_node: cst.Call, updated_node: cst.Call
    ) -> cst.BaseExpression:
        # 1. Rewrite unsafe eval(...) -> ast.literal_eval(...) (CWE-95)
        is_eval = (
            isinstance(updated_node.func, cst.Name)
            and updated_node.func.value == "eval"
        ) or (
            isinstance(updated_node.func, cst.Attribute)
            and isinstance(updated_node.func.value, cst.Name)
            and updated_node.func.value.value == "builtins"
            and updated_node.func.attr.value == "eval"
        )
        if is_eval and updated_node.args and self._is_cwe_allowed("CWE-95", original_node):
            self.needs_ast_import = True
            self.applied_patches.append("Rewrote eval() to ast.literal_eval()")
            first_arg = updated_node.args[0].with_changes(
                comma=cst.MaybeSentinel.DEFAULT
            )
            return updated_node.with_changes(
                func=cst.Attribute(
                    value=cst.Name("ast"), attr=cst.Name("literal_eval")
                ),
                args=[first_arg],
            )

        # 2. Rewrite dynamic SQL in cursor.execute(...) / executemany(...) (CWE-89)
        if (
            self._is_cwe_allowed("CWE-89", original_node)
            and isinstance(updated_node.func, cst.Attribute)
            and updated_node.func.attr.value in SQL_EXEC_METHODS
            and updated_node.args
        ):
            sql_arg = updated_node.args[0]
            rewritten = _rewrite_sql_expression(
                sql_arg.value, self._tainted_sql_exprs
            )
            if rewritten is not None:
                sql_template, params = rewritten
                self.applied_patches.append(
                    f"Parameterized {updated_node.func.attr.value}() SQL query"
                )
                tuple_elements = [cst.Element(value=p) for p in params]
                params_tuple = cst.Tuple(elements=tuple_elements)
                new_args = [
                    cst.Arg(value=_make_string_node(sql_template)),
                    cst.Arg(value=params_tuple),
                    *updated_node.args[1:],
                ]
                return updated_node.with_changes(args=new_args)

        # 3. Rewrite OS Command Injection (CWE-78): subprocess.*(..., shell=True)
        if (
            self._is_cwe_allowed("CWE-78", original_node)
            and isinstance(updated_node.func, cst.Attribute)
            and isinstance(updated_node.func.value, cst.Name)
            and updated_node.func.value.value == "subprocess"
            and updated_node.func.attr.value in SUBPROCESS_FUNCS
        ):
            has_shell_true = any(
                arg.keyword is not None
                and arg.keyword.value == "shell"
                and isinstance(arg.value, cst.Name)
                and arg.value.value == "True"
                for arg in updated_node.args
            )
            if has_shell_true:
                new_args: list[cst.Arg] = []
                for idx, arg in enumerate(updated_node.args):
                    if (
                        arg.keyword is not None
                        and arg.keyword.value == "shell"
                        and isinstance(arg.value, cst.Name)
                        and arg.value.value == "True"
                    ):
                        new_args.append(arg.with_changes(value=cst.Name("False")))
                    elif (idx == 0 and arg.keyword is None) or (
                        arg.keyword is not None and arg.keyword.value == "args"
                    ):
                        wrapped = _wrap_in_shlex_split(arg.value)
                        if wrapped is not arg.value:
                            self.needs_shlex_import = True
                        new_args.append(arg.with_changes(value=wrapped))
                    else:
                        new_args.append(arg)

                self.applied_patches.append(
                    f"Secured subprocess.{updated_node.func.attr.value}() with shell=False and shlex.split()"
                )
                return updated_node.with_changes(args=new_args)

        # 4. Rewrite OS Command Injection (CWE-78): os.system(cmd) -> subprocess.run(shlex.split(cmd), shell=False, check=True)
        if (
            self._is_cwe_allowed("CWE-78", original_node)
            and isinstance(updated_node.func, cst.Attribute)
            and isinstance(updated_node.func.value, cst.Name)
            and updated_node.func.value.value == "os"
            and updated_node.func.attr.value == "system"
            and updated_node.args
        ):
            cmd_expr = updated_node.args[0].value
            safe_cmd = _wrap_in_shlex_split(cmd_expr)
            if safe_cmd is not cmd_expr:
                self.needs_shlex_import = True
            self.needs_subprocess_import = True
            self.applied_patches.append(
                "Replaced os.system() with subprocess.run(shlex.split(...), shell=False, check=True)"
            )
            return cst.Call(
                func=cst.Attribute(
                    value=cst.Name("subprocess"), attr=cst.Name("run")
                ),
                args=[
                    cst.Arg(value=safe_cmd),
                    cst.Arg(
                        keyword=cst.Name("shell"),
                        value=cst.Name("False"),
                        equal=cst.AssignEqual(
                            whitespace_before=cst.SimpleWhitespace(""),
                            whitespace_after=cst.SimpleWhitespace(""),
                        ),
                    ),
                    cst.Arg(
                        keyword=cst.Name("check"),
                        value=cst.Name("True"),
                        equal=cst.AssignEqual(
                            whitespace_before=cst.SimpleWhitespace(""),
                            whitespace_after=cst.SimpleWhitespace(""),
                        ),
                    ),
                ],
            )

        # 5. Rewrite Weak Cryptography (CWE-327): hashlib.md5/sha1 -> hashlib.sha256
        if (
            self._is_cwe_allowed("CWE-327", original_node)
            and isinstance(updated_node.func, cst.Attribute)
            and isinstance(updated_node.func.value, cst.Name)
            and updated_node.func.value.value == "hashlib"
        ):
            attr_name = updated_node.func.attr.value
            if attr_name in WEAK_HASH_ALGOS:
                self.applied_patches.append(
                    f"Upgraded weak hashlib.{attr_name}() to hashlib.sha256()"
                )
                return updated_node.with_changes(
                    func=updated_node.func.with_changes(attr=cst.Name("sha256"))
                )
            if attr_name == "new" and updated_node.args:
                algo_lit = _extract_string_literal(updated_node.args[0].value)
                if algo_lit and algo_lit.lower() in WEAK_HASH_ALGOS:
                    self.applied_patches.append(
                        f"Upgraded weak hashlib.new('{algo_lit}') to hashlib.new('sha256')"
                    )
                    new_args = [
                        updated_node.args[0].with_changes(
                            value=_make_string_node("sha256")
                        ),
                        *updated_node.args[1:],
                    ]
                    return updated_node.with_changes(args=new_args)

        return updated_node

    def leave_Module(
        self, original_node: cst.Module, updated_node: cst.Module
    ) -> cst.Module:
        imports_to_add: list[cst.SimpleStatementLine] = []
        if self.needs_ast_import and not self.has_ast_import:
            imports_to_add.append(
                cst.SimpleStatementLine(
                    body=[cst.Import(names=[cst.ImportAlias(name=cst.Name("ast"))])]
                )
            )
        if self.needs_os_import and not self.has_os_import:
            imports_to_add.append(
                cst.SimpleStatementLine(
                    body=[cst.Import(names=[cst.ImportAlias(name=cst.Name("os"))])]
                )
            )
        if self.needs_shlex_import and not self.has_shlex_import:
            imports_to_add.append(
                cst.SimpleStatementLine(
                    body=[cst.Import(names=[cst.ImportAlias(name=cst.Name("shlex"))])]
                )
            )
        if self.needs_subprocess_import and not self.has_subprocess_import:
            imports_to_add.append(
                cst.SimpleStatementLine(
                    body=[
                        cst.Import(
                            names=[cst.ImportAlias(name=cst.Name("subprocess"))]
                        )
                    ]
                )
            )

        if not imports_to_add:
            return updated_node

        body = list(updated_node.body)
        insert_idx = 0

        if (
            body
            and isinstance(body[0], cst.SimpleStatementLine)
            and len(body[0].body) == 1
            and isinstance(body[0].body[0], cst.Expr)
            and isinstance(
                body[0].body[0].value, (cst.SimpleString, cst.ConcatenatedString)
            )
        ):
            insert_idx = 1

        while insert_idx < len(body):
            stmt = body[insert_idx]
            if isinstance(stmt, cst.SimpleStatementLine) and any(
                isinstance(item, (cst.Import, cst.ImportFrom)) for item in stmt.body
            ):
                insert_idx += 1
            else:
                break

        new_body = body[:insert_idx] + imports_to_add + body[insert_idx:]
        return updated_node.with_changes(body=new_body)


def patch_code(
    source_code: str, vulnerabilities: list[dict[str, Any]] | None = None
) -> tuple[str, list[str]]:
    """Apply deterministic LibCST transformations to patch detected vulnerabilities.

    When `vulnerabilities` is an explicit empty list `[]`, no patches are applied
    (preserving code where all candidate findings were filtered as false positives).
    """
    logs: list[str] = []
    if vulnerabilities is not None and len(vulnerabilities) == 0:
        logs.append("[patcher] No confirmed vulnerabilities to patch")
        return source_code, logs

    try:
        module = cst.parse_module(source_code)
    except cst.ParserSyntaxError as exc:
        logs.append(f"[patcher] Failed to parse source with LibCST: {exc}")
        return source_code, logs

    allowed_cwes = (
        {str(v["cwe_id"]) for v in vulnerabilities if "cwe_id" in v}
        if vulnerabilities is not None
        else None
    )
    allowed_targets = (
        {(int(v["line"]), str(v["cwe_id"])) for v in vulnerabilities if "line" in v and "cwe_id" in v}
        if vulnerabilities is not None
        else None
    )

    wrapper = MetadataWrapper(module)
    transformer = SecurityCSTTransformer(
        allowed_cwes=allowed_cwes, allowed_targets=allowed_targets
    )
    patched_module = wrapper.visit(transformer)
    patched_code = patched_module.code

    if transformer.applied_patches:
        for detail in transformer.applied_patches:
            logs.append(f"[patcher] {detail}")
    else:
        count = len(vulnerabilities or [])
        logs.append(f"[patcher] No CST changes required (input issues: {count})")

    return patched_code, logs
