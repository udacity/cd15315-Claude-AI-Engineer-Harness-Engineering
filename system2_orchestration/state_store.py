from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HOT_STATE_MAX_BYTES = 5120  # ~5 KB budget


@dataclass
class DefectRecord:
    defect_id: str
    shift_id: str
    severity: str
    component: str
    summary: str
    created_at: str


class TieredStateStore:
    """Tiered storage: SQLite for historical/bulk defects, small JSON file for hot state (< ~5 KB)."""

    def __init__(self, db_path: Path, hot_state_path: Path) -> None:
        self.db_path = db_path
        self.hot_state_path = hot_state_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.hot_state_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS defects (
                    defect_id TEXT PRIMARY KEY,
                    shift_id TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    component TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS shift_runs (
                    run_id TEXT PRIMARY KEY,
                    shift_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    processed_count INTEGER NOT NULL,
                    updated_at_epoch REAL NOT NULL
                )
                """
            )

    def insert_defects(self, defects: list[DefectRecord]) -> None:
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO defects (
                    defect_id, shift_id, severity, component, summary, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        d.defect_id,
                        d.shift_id,
                        d.severity,
                        d.component,
                        d.summary,
                        d.created_at,
                    )
                    for d in defects
                ],
            )

    def count_all_defects(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM defects").fetchone()
            return int(row["cnt"]) if row else 0

    def query_defects_slice(
        self,
        shift_id: str,
        severities: list[str] | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """SQL-filtered slice for a shift/severity window rather than loading full history."""
        clauses = ["shift_id = ?"]
        params: list[Any] = [shift_id]

        if severities:
            placeholders = ",".join("?" for _ in severities)
            clauses.append(f"severity IN ({placeholders})")
            params.extend(severities)

        params.append(limit)
        sql = (
            "SELECT defect_id, shift_id, severity, component, summary, created_at "
            f"FROM defects WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at ASC LIMIT ?"
        )

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def write_hot_state(self, state: dict[str, Any], max_bytes: int = HOT_STATE_MAX_BYTES) -> int:
        compact_state = {
            "run_id": state["run_id"],
            "shift_id": state["shift_id"],
            "phase": state.get("phase", "active"),
            "last_defect_id": state.get("last_defect_id"),
            "processed_ids": list(state.get("processed_ids", []))[-25:],
            "counts": state.get("counts", {"total": 0, "critical": 0}),
            "heartbeat_epoch": float(state["heartbeat_epoch"]),
        }
        serialized = json.dumps(compact_state, separators=(",", ":"))
        size_bytes = len(serialized.encode("utf-8"))
        if size_bytes > max_bytes:
            raise ValueError(
                f"Hot state size ({size_bytes} bytes) exceeds budget ({max_bytes} bytes)."
            )
        self.hot_state_path.write_text(serialized, encoding="utf-8")
        return size_bytes

    def read_hot_state(self) -> dict[str, Any] | None:
        if not self.hot_state_path.exists():
            return None
        return json.loads(self.hot_state_path.read_text(encoding="utf-8"))

    def hot_state_size_bytes(self) -> int:
        if not self.hot_state_path.exists():
            return 0
        return self.hot_state_path.stat().st_size

    def record_shift_run(
        self,
        run_id: str,
        shift_id: str,
        status: str,
        processed_count: int,
        updated_at_epoch: float,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO shift_runs (
                    run_id, shift_id, status, processed_count, updated_at_epoch
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, shift_id, status, processed_count, updated_at_epoch),
            )