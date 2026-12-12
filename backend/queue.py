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
    play_status TEXT NOT NULL DEFAULT 'Played',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def connect(path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open the queue database and make sure the schema exists."""
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Add columns that databases created by earlier versions lack."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
    if "play_status" not in columns:
        conn.execute("ALTER TABLE jobs ADD COLUMN play_status TEXT NOT NULL DEFAULT 'Played'")
        conn.commit()


def enqueue(conn: sqlite3.Connection, title: str, play_status: str = "Played") -> int:
    """Insert a pending job for a game title and return its id."""
    cursor = conn.execute(
        "INSERT INTO jobs (title, play_status) VALUES (?, ?)", (title, play_status)
    )
    conn.commit()
    return int(cursor.lastrowid or 0)


def claim_next(conn: sqlite3.Connection) -> sqlite3.Row | None:
    """Atomically move the oldest pending job to running and return it (or None)."""
    row = conn.execute(
        """
        UPDATE jobs SET status = 'running'
        WHERE id = (SELECT id FROM jobs WHERE status = 'pending' ORDER BY id LIMIT 1)
        RETURNING id, title, play_status
        """
    ).fetchone()
    conn.commit()
    return row


def requeue_running(conn: sqlite3.Connection) -> int:
    """Move jobs left in 'running' (from a crashed worker) back to 'pending'. Return the count."""
    cursor = conn.execute("UPDATE jobs SET status = 'pending' WHERE status = 'running'")
    conn.commit()
    return cursor.rowcount


def set_status(conn: sqlite3.Connection, job_id: int, status: str) -> None:
    """Set a job's status (used by the worker to mark done or failed)."""
    conn.execute("UPDATE jobs SET status = ? WHERE id = ?", (status, job_id))
    conn.commit()


def count_by_status(conn: sqlite3.Connection) -> dict[str, int]:
    """Return how many jobs exist per status."""
    rows = conn.execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status").fetchall()
    return {row["status"]: row["n"] for row in rows}
