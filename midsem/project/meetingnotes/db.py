"""SQLite history of meetings (one table, see the data model)."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    source TEXT NOT NULL,
    file_path TEXT,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    transcript TEXT,
    notes_json TEXT,
    error TEXT
)
"""
STATUSES = ("uploading", "transcribing", "summarizing", "done", "failed")
_lock = threading.Lock()


class Database:
    """Thin wrapper so the rest of the app never writes SQL."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._conn()
        try:
            conn.execute(SCHEMA)
            conn.commit()
        finally:
            conn.close()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    def _run(self, sql: str, params: tuple = (), fetch: str | None = None):
        with _lock:
            conn = self._conn()
            try:
                cur = conn.execute(sql, params)
                result = cur.fetchall() if fetch == "all" else cur.fetchone() if fetch == "one" else cur.lastrowid
                conn.commit()
                return result
            finally:
                conn.close()

    def create(self, title: str, source: str, file_path: str | None, status: str = "uploading") -> int:
        return self._run(
            "INSERT INTO meetings (title, source, file_path, created_at, status) VALUES (?,?,?,?,?)",
            (title, source, file_path, datetime.now().isoformat(timespec="seconds"), status),
        )

    def get(self, meeting_id: int) -> dict | None:
        row = self._run("SELECT * FROM meetings WHERE id=?", (meeting_id,), "one")
        return self._to_dict(row) if row else None

    def list(self) -> list[dict]:
        rows = self._run("SELECT * FROM meetings ORDER BY created_at DESC, id DESC", (), "all")
        return [self._to_dict(r) for r in rows]

    def update(self, meeting_id: int, **fields) -> None:
        if not fields:
            return
        if "status" in fields and fields["status"] not in STATUSES:
            raise ValueError(f"unknown status {fields['status']}")
        cols = ", ".join(f"{k}=?" for k in fields)
        self._run(f"UPDATE meetings SET {cols} WHERE id=?", (*fields.values(), meeting_id))

    def delete(self, meeting_id: int) -> None:
        self._run("DELETE FROM meetings WHERE id=?", (meeting_id,))

    @staticmethod
    def _to_dict(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["notes"] = json.loads(d["notes_json"]) if d.get("notes_json") else None
        return d
