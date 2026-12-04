"""FastAPI server exposing PatchGuard AI deterministic review and history APIs."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.db import db
from backend.graph import run_review


class ReviewRequest(BaseModel):
    """Input payload for POST /api/review."""

    source_code: str = Field(..., min_length=1, description="Python source code to review")
    filename: str = Field(default="snippet.py", description="Optional source filename")


class VulnerabilityItem(BaseModel):
    """Structured security finding returned by the scanner."""

    rule_id: str
    type: str
    cwe_id: str
    severity: str
    line: int
    col: int = 0
    symbol: str = ""
    message: str
    engine: str = "ast"
    confidence_score: float = 1.0


class ReviewResponse(BaseModel):
    """Persisted scan, patch, and verification report."""

    id: str
    created_at: str
    filename: str
    source_code: str
    patched_code: str
    vulnerabilities: list[VulnerabilityItem]
    test_passed: bool
    retry_count: int
    agent_logs: list[str]
    storage_backend: str


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await db.init()
    try:
        yield
    finally:
        await db.close()


app = FastAPI(
    title="PatchGuard AI Backend",
    description="Deterministic multi-agent code review and automated vulnerability patching API.",
    version="0.1.0",
    lifespan=lifespan,
)

cors_origins = os.environ.get(
    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in cors_origins if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health_check() -> dict[str, str]:
    """Return service health and active database backend."""
    backend = await db.init()
    return {"status": "ok", "database": backend}


@app.post("/api/review", response_model=ReviewResponse)
async def create_review(payload: ReviewRequest) -> dict[str, Any]:
    """Run the deterministic LangGraph review workflow and save the report."""
    result = await asyncio.to_thread(
        run_review, payload.source_code, payload.filename
    )
    saved = await db.save_report(
        {
            "filename": payload.filename,
            "source_code": result["source_code"],
            "patched_code": result["patched_code"],
            "vulnerabilities": result["vulnerabilities"],
            "test_passed": result["test_passed"],
            "retry_count": result["retry_count"],
            "agent_logs": result["agent_logs"],
        }
    )
    return saved


@app.get("/api/history", response_model=list[ReviewResponse])
async def list_history(
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    """Fetch past scan reports sorted newest first."""
    return await db.get_history(limit=limit)

