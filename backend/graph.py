"""Deterministic LangGraph StateGraph workflow for PatchGuard AI."""

from __future__ import annotations

from typing import Any, Literal, NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from backend.patcher import patch_code
from backend.scanner import scan_code
from backend.verifier import verify_patch

MAX_RETRIES = 3


class ReviewState(TypedDict):
    """Shared deterministic state passed between LangGraph nodes."""

    source_code: str
    filename: NotRequired[str]
    vulnerabilities: list[dict[str, Any]]
    patched_code: str
    test_passed: bool
    retry_count: int
    agent_logs: list[str]


def scanner_node(state: ReviewState) -> dict[str, Any]:
    """Node 1: Scan source code deterministically using Python AST, Semgrep rules, and ML filter."""
    source_code = state["source_code"]
    filename = state.get("filename", "")
    logs = list(state.get("agent_logs", []))
    vulnerabilities, scan_logs = scan_code(source_code, filename=filename)
    logs.extend(scan_logs)

    return {
        "vulnerabilities": vulnerabilities,
        "patched_code": state.get("patched_code") or source_code,
        "test_passed": False,
        "retry_count": state.get("retry_count", 0),
        "agent_logs": logs,
    }


def patcher_node(state: ReviewState) -> dict[str, Any]:
    """Node 2: Rewrite detected vulnerabilities deterministically with LibCST."""
    logs = list(state.get("agent_logs", []))
    retry_count = state.get("retry_count", 0)
    target_code = state.get("patched_code") or state["source_code"]
    if retry_count == 0:
        target_code = state["source_code"]

    vulnerabilities = state.get("vulnerabilities", [])
    patched_code, patch_logs = patch_code(target_code, vulnerabilities)
    if retry_count > 0:
        logs.append(f"[patcher] Retry attempt {retry_count}/{MAX_RETRIES}")
    logs.extend(patch_logs)

    return {
        "patched_code": patched_code,
        "agent_logs": logs,
    }


def verifier_node(state: ReviewState) -> dict[str, Any]:
    """Node 3: Verify patched code using pytest (Docker sandbox or subprocess)."""
    logs = list(state.get("agent_logs", []))
    patched_code = state.get("patched_code", state["source_code"])
    retry_count = state.get("retry_count", 0)

    passed, verify_logs = verify_patch(patched_code)
    logs.extend(verify_logs)

    next_retry_count = retry_count if passed else retry_count + 1
    if not passed:
        logs.append(
            f"[verifier] Verification failed (retry_count={next_retry_count}/{MAX_RETRIES})"
        )

    return {
        "test_passed": passed,
        "retry_count": next_retry_count,
        "agent_logs": logs,
    }


def route_after_verification(
    state: ReviewState,
) -> Literal["patcher_node", "__end__"]:
    """Route back to patcher_node if verification failed and retries remain."""
    if not state.get("test_passed", False) and state.get("retry_count", 0) < MAX_RETRIES:
        return "patcher_node"
    return END


def build_review_graph():
    """Compile and return the deterministic PatchGuard StateGraph."""
    builder = StateGraph(ReviewState)
    builder.add_node("scanner_node", scanner_node)
    builder.add_node("patcher_node", patcher_node)
    builder.add_node("verifier_node", verifier_node)

    builder.add_edge(START, "scanner_node")
    builder.add_edge("scanner_node", "patcher_node")
    builder.add_edge("patcher_node", "verifier_node")
    builder.add_conditional_edges(
        "verifier_node",
        route_after_verification,
        {
            "patcher_node": "patcher_node",
            END: END,
        },
    )
    return builder.compile()


review_graph = build_review_graph()


def run_review(source_code: str, filename: str = "") -> ReviewState:
    """Execute the full deterministic scan -> patch -> verify pipeline."""
    initial_state: ReviewState = {
        "source_code": source_code,
        "filename": filename,
        "vulnerabilities": [],
        "patched_code": "",
        "test_passed": False,
        "retry_count": 0,
        "agent_logs": [],
    }
    return review_graph.invoke(initial_state)

