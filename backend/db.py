"""Database persistence with pymongo AsyncMongoClient and automatic SQLite fallback."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pymongo import AsyncMongoClient, DESCENDING

DEFAULT_MONGODB_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
DEFAULT_DB_NAME = os.environ.get("MONGODB_DB", "patchguard")
DEFAULT_SQLITE_PATH = Path(__file__).resolve().parent / "patchguard_history.db"


class ReportDatabase:
    """Manages scan report persistence in MongoDB with automatic SQLite fallback."""

    def __init__(
        self,
        mongodb_uri: str = DEFAULT_MONGODB_URI,
        db_name: str = DEFAULT_DB_NAME,
        sqlite_path: Path | str = DEFAULT_SQLITE_PATH,
    ) -> None:
        self.mongodb_uri = mongodb_uri
        self.db_name = db_name
        self.sqlite_path = sqlite_path
        self._mongo_client: AsyncMongoClient | None = None
        self._sqlite_conn: sqlite3.Connection | None = None
        self._backend: str | None = None
        self._lock = asyncio.Lock()

    @property
    def backend(self) -> str:
        return self._backend or "uninitialized"

    async def init(self) -> str:
        """Connect to MongoDB via AsyncMongoClient, falling back to SQLite if offline."""
        async with self._lock:
            if self._backend is not None:
                return self._backend

            client: AsyncMongoClient | None = None
            try:
                client = AsyncMongoClient(
                    self.mongodb_uri,
                    serverSelectionTimeoutMS=1500,
                    connectTimeoutMS=1500,
                    socketTimeoutMS=1500,
                )
                await asyncio.wait_for(client.admin.command("ping"), timeout=2.0)
                self._mongo_client = client
                self._backend = "mongodb"
                return self._backend
            except Exception:
                if client is not None:
                    await client.close()
                self._mongo_client = None

            self._init_sqlite_sync()
            self._backend = "sqlite"
            return self._backend

    def _init_sqlite_sync(self) -> None:
        try:
            conn = sqlite3.connect(str(self.sqlite_path), check_same_thread=False)
        except sqlite3.Error:
            conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_reports (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                filename TEXT,
                source_code TEXT NOT NULL,
                patched_code TEXT NOT NULL,
                vulnerabilities_json TEXT NOT NULL,
                test_passed INTEGER NOT NULL,
                retry_count INTEGER NOT NULL,
                agent_logs_json TEXT NOT NULL,
                storage_backend TEXT NOT NULL
            )
            """
        )
        conn.commit()
        self._sqlite_conn = conn

    async def close(self) -> None:
        async with self._lock:
            if self._mongo_client is not None:
                await self._mongo_client.close()
                self._mongo_client = None
            if self._sqlite_conn is not None:
                self._sqlite_conn.close()
                self._sqlite_conn = None
            self._backend = None

    async def save_report(self, report: dict[str, Any]) -> dict[str, Any]:
        """Persist a scan report and return the normalized record."""
        backend = await self.init()
        record = {
            "id": report.get("id") or str(uuid.uuid4()),
            "created_at": report.get("created_at")
            or datetime.now(timezone.utc).isoformat(),
            "filename": report.get("filename") or "snippet.py",
            "source_code": report["source_code"],
            "patched_code": report["patched_code"],
            "vulnerabilities": list(report.get("vulnerabilities", [])),
            "test_passed": bool(report.get("test_passed", False)),
            "retry_count": int(report.get("retry_count", 0)),
            "agent_logs": list(report.get("agent_logs", [])),
            "storage_backend": backend,
        }

        if backend == "mongodb" and self._mongo_client is not None:
            collection = self._mongo_client[self.db_name]["scan_reports"]
            doc = dict(record)
            doc["_id"] = record["id"]
            await collection.insert_one(doc)
            return record

        await asyncio.to_thread(self._sqlite_insert_sync, record)
        return record

    def _sqlite_insert_sync(self, record: dict[str, Any]) -> None:
        assert self._sqlite_conn is not None
        self._sqlite_conn.execute(
            """
            INSERT INTO scan_reports (
                id, created_at, filename, source_code, patched_code,
                vulnerabilities_json, test_passed, retry_count,
                agent_logs_json, storage_backend
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["id"],
                record["created_at"],
                record["filename"],
                record["source_code"],
                record["patched_code"],
                json.dumps(record["vulnerabilities"]),
                1 if record["test_passed"] else 0,
                record["retry_count"],
                json.dumps(record["agent_logs"]),
                record["storage_backend"],
            ),
        )
        self._sqlite_conn.commit()

    async def get_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Fetch past scan reports ordered newest first."""
        backend = await self.init()
        if backend == "mongodb" and self._mongo_client is not None:
            collection = self._mongo_client[self.db_name]["scan_reports"]
            cursor = (
                collection.find({}, {"_id": 0})
                .sort("created_at", DESCENDING)
                .limit(limit)
            )
            return await cursor.to_list(length=limit)

        return await asyncio.to_thread(self._sqlite_fetch_sync, limit)

    def _sqlite_fetch_sync(self, limit: int) -> list[dict[str, Any]]:
        assert self._sqlite_conn is not None
        rows = self._sqlite_conn.execute(
            """
            SELECT id, created_at, filename, source_code, patched_code,
                   vulnerabilities_json, test_passed, retry_count,
                   agent_logs_json, storage_backend
            FROM scan_reports
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "filename": row["filename"],
                    "source_code": row["source_code"],
                    "patched_code": row["patched_code"],
                    "vulnerabilities": json.loads(row["vulnerabilities_json"]),
                    "test_passed": bool(row["test_passed"]),
                    "retry_count": int(row["retry_count"]),
                    "agent_logs": json.loads(row["agent_logs_json"]),
                    "storage_backend": row["storage_backend"],
                }
            )
        return results


db = ReportDatabase()

