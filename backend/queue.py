"""SQLite-backed import queue. Stdlib only; one file, created on first use."""

from __future__ import annotations

import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "importer.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def connect(path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open the queue database and make sure the schema exists."""
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def enqueue(conn: sqlite3.Connection, title: str) -> int:
    """Insert a pending job for a game title and return its id."""
    cursor = conn.execute("INSERT INTO jobs (title) VALUES (?)", (title,))
    conn.commit()
    return int(cursor.lastrowid or 0)


def count_by_status(conn: sqlite3.Connection) -> dict[str, int]:
    """Return how many jobs exist per status."""
    rows = conn.execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status").fetchall()
    return {row["status"]: row["n"] for row in rows}
