from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Iterable

DEFECTS_SINCE_SQL = """
SELECT id, ts, shift, component, severity, description
FROM defects
WHERE ts > ?
ORDER BY ts DESC
LIMIT ?
"""

_ALLOWED_TABLES = {"defects"}


class WarmStore:
    """Indexed SQLite warm store for per-shift defect records."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self) -> None:
        """Create the defects table and required indexes."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS defects (
                    id TEXT PRIMARY KEY,
                    ts TEXT NOT NULL,
                    shift TEXT NOT NULL,
                    component TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    description TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_defects_shift_ts
                ON defects (shift, ts)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_defects_ts
                ON defects (ts)
                """
            )
            conn.commit()

    def column_names(self, table: str = "defects") -> list[str]:
        """Return column names for the given table."""
        if table not in _ALLOWED_TABLES:
            raise ValueError(f"Unsupported table: {table}")
        with self._connect() as conn:
            rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
            return [str(row["name"]) for row in rows]

    def has_index_on(self, table: str, columns: Iterable[str]) -> bool:
        """Return True if an index exists on `table` with the exact column sequence."""
        if table not in _ALLOWED_TABLES:
            raise ValueError(f"Unsupported table: {table}")
        target_cols = tuple(columns)
        with self._connect() as conn:
            indexes = conn.execute(f"PRAGMA index_list({table})").fetchall()
            for idx in indexes:
                idx_name = str(idx["name"])
                info_rows = conn.execute(f'PRAGMA index_info("{idx_name}")').fetchall()
                idx_cols = tuple(
                    str(row["name"])
                    for row in sorted(info_rows, key=lambda r: int(r["seqno"]))
                    if row["name"] is not None
                )
                if idx_cols == target_cols:
                    return True
        return False

    def count(self, table: str = "defects") -> int:
        """Return total number of rows in the given table."""
        if table not in _ALLOWED_TABLES:
            raise ValueError(f"Unsupported table: {table}")
        with self._connect() as conn:
            row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {table}").fetchone()
            return int(row["cnt"]) if row is not None else 0

    def fetch_by_id(self, defect_id: str) -> dict[str, Any] | None:
        """Fetch a single defect row by id."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, ts, shift, component, severity, description
                FROM defects
                WHERE id = ?
                """,
                (defect_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def all_defects(self) -> list[dict[str, Any]]:
        """Return all defect rows from the defects table."""
        with self._connect() as conn:
            cursor = conn.execute(
                """
                SELECT id, ts, shift, component, severity, description
                FROM defects
                ORDER BY ts ASC, id ASC
                """
            )
            return [dict(row) for row in cursor.fetchall()]

    def insert_defect(self, defect: dict[str, Any]) -> None:
        """Insert or replace a single defect row."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO defects (id, ts, shift, component, severity, description)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    defect["id"],
                    defect["ts"],
                    defect["shift"],
                    defect["component"],
                    defect["severity"],
                    defect["description"],
                ),
            )
            conn.commit()

    def insert_many(self, defects: list[dict[str, Any]]) -> None:
        """Insert or replace multiple defect rows."""
        if not defects:
            return
        rows = [
            (
                d["id"],
                d["ts"],
                d["shift"],
                d["component"],
                d["severity"],
                d["description"],
            )
            for d in defects
        ]
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO defects (id, ts, shift, component, severity, description)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()

    def defects_since(self, ts: str, limit: int = 50) -> list[dict[str, Any]]:
        """Return defect rows with ts > given timestamp ordered by ts DESC."""
        with self._connect() as conn:
            cursor = conn.execute(DEFECTS_SINCE_SQL, (ts, limit))
            return [dict(row) for row in cursor.fetchall()]

    def explain_defects_since(self, ts: str, limit: int = 50) -> list[tuple[Any, ...]]:
        """Return raw EXPLAIN QUERY PLAN row tuples for defects_since."""
        with self._connect() as conn:
            cursor = conn.execute(f"EXPLAIN QUERY PLAN {DEFECTS_SINCE_SQL}", (ts, limit))
            return [tuple(row) for row in cursor.fetchall()]