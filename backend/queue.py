"""SQLite-backed import queue. Stdlib only; one file, created on first use.

Job states: pending -> running -> done | failed, plus needs_input (no confident IGDB match,
waiting for the user) and ready (matched, waiting for Backloggd to be reachable).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from backend.igdb import steam_app_id

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "importer.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    play_status TEXT NOT NULL DEFAULT 'Played',
    error TEXT,
    slug TEXT,
    candidates TEXT,
    list_name TEXT,
    name TEXT,
    only_new INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS banned_apps (
    appid INTEGER PRIMARY KEY,
    name TEXT,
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
    if "only_new" not in columns:
        conn.execute("ALTER TABLE jobs ADD COLUMN only_new INTEGER NOT NULL DEFAULT 0")
        conn.commit()
    for column in ("error", "slug", "candidates", "list_name", "name"):
        if column not in columns:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT")
            conn.commit()


def enqueue(
    conn: sqlite3.Connection, title: str, play_status: str = "Played", list_name: str | None = None
) -> int:
    """Insert a pending job and return its id. An empty `play_status` leaves the status alone."""
    cursor = conn.execute(
        "INSERT INTO jobs (title, play_status, list_name) VALUES (?, ?, ?)",
        (title, play_status, list_name),
    )
    conn.commit()
    return int(cursor.lastrowid or 0)


def enqueue_games(
    conn: sqlite3.Connection,
    games: list[tuple[str, str | None]],
    play_status: str,
    list_name: str | None = None,
    *,
    only_new: bool = False,
) -> int:
    """Insert (title, display name) jobs in one transaction. Return how many were new.

    A game already queued with the same status and list is skipped, so importing a
    library again adds only what was bought since. `only_new` leaves the status alone
    on games already marked Played or Playing.
    """
    added = 0
    with conn:
        for title, name in games:
            added += conn.execute(
                """
                INSERT INTO jobs (title, name, play_status, list_name, only_new)
                SELECT ?1, ?2, ?3, ?4, ?5 WHERE NOT EXISTS (
                    SELECT 1 FROM jobs WHERE title = ?1 AND play_status = ?3 AND list_name IS ?4
                )
                """,
                (title, name, play_status, list_name, only_new),
            ).rowcount
    return added


def claim_next(conn: sqlite3.Connection, *, include_ready: bool = True) -> sqlite3.Row | None:
    """Atomically move the oldest waiting job to running and return it (or None).

    `include_ready=False` skips matched jobs, for when Backloggd is unreachable.
    """
    row = conn.execute(
        """
        UPDATE jobs SET status = 'running'
        WHERE id = (
            SELECT id FROM jobs WHERE status = 'pending' OR (status = 'ready' AND ?)
            ORDER BY id LIMIT 1
        )
        RETURNING id, title, play_status, list_name, slug, only_new
        """,
        (include_ready,),
    ).fetchone()
    conn.commit()
    return row


def requeue_running(conn: sqlite3.Connection) -> int:
    """Move jobs left in 'running' (from a crashed worker) back to 'pending'. Return the count."""
    cursor = conn.execute("UPDATE jobs SET status = 'pending' WHERE status = 'running'")
    conn.commit()
    return cursor.rowcount


def set_status(
    conn: sqlite3.Connection, job_id: int, status: str, error: str | None = None
) -> None:
    """Set a job's status (used by the worker to record the outcome)."""
    conn.execute("UPDATE jobs SET status = ?, error = ? WHERE id = ?", (status, error, job_id))
    conn.commit()


def set_slug(
    conn: sqlite3.Connection, job_id: int, slug: str, name: str | None = None
) -> None:
    """Remember the matched game, so a later attempt does not look it up again."""
    conn.execute(
        "UPDATE jobs SET slug = ?, name = COALESCE(?, name), candidates = NULL WHERE id = ?",
        (slug, name, job_id),
    )
    conn.commit()


def set_needs_input(
    conn: sqlite3.Connection,
    job_id: int,
    candidates: list[dict[str, Any]],
    reason: str,
    name: str | None = None,
) -> None:
    """Park a job until the user picks a candidate or corrects the title."""
    conn.execute(
        "UPDATE jobs SET status = 'needs_input', candidates = ?, error = ?,"
        " name = COALESCE(?, name) WHERE id = ?",
        (json.dumps(candidates), reason, name, job_id),
    )
    conn.commit()


def choose_candidate(conn: sqlite3.Connection, job_id: int, slug: str) -> bool:
    """Queue a needs_input job with one of its candidates. False if not applicable."""
    cursor = conn.execute(
        """
        UPDATE jobs SET status = 'pending', slug = ?, candidates = NULL, error = NULL
        WHERE id = ? AND status = 'needs_input'
          AND EXISTS (SELECT 1 FROM json_each(jobs.candidates) WHERE value ->> 'slug' = ?)
        """,
        (slug, job_id, slug),
    )
    conn.commit()
    return cursor.rowcount == 1


def correct_title(conn: sqlite3.Connection, job_id: int, title: str) -> bool:
    """Replace the title of a needs_input or failed job and queue it. False if not applicable."""
    cursor = conn.execute(
        """
        UPDATE jobs SET status = 'pending', title = ?, name = NULL, slug = NULL, candidates = NULL, error = NULL
        WHERE id = ? AND status IN ('needs_input', 'failed')
        """,
        (title, job_id),
    )
    conn.commit()
    return cursor.rowcount == 1


def list_jobs(conn: sqlite3.Connection, limit: int = 200) -> list[dict[str, Any]]:
    """Return the newest jobs first, with `candidates` decoded.

    Jobs needing the user are included however old they are, so a large import
    does not push them out of sight.
    """
    rows = conn.execute(
        "SELECT id, title, name, play_status, list_name, status, error, candidates, created_at"
        " FROM jobs WHERE status IN ('needs_input', 'failed')"
        " OR id IN (SELECT id FROM jobs ORDER BY id DESC LIMIT ?)"
        " ORDER BY id DESC",
        (limit,),
    ).fetchall()
    jobs = []
    for row in rows:
        app_id = steam_app_id(row["title"])
        candidates = json.loads(row["candidates"] or "[]")
        jobs.append({**dict(row), "candidates": candidates, "appid": app_id and int(app_id)})
    return jobs


def remove(conn: sqlite3.Connection, job_id: int) -> bool:
    """Delete a job. False if it does not exist or the worker is busy with it."""
    cursor = conn.execute("DELETE FROM jobs WHERE id = ? AND status != 'running'", (job_id,))
    conn.commit()
    return cursor.rowcount == 1


def cancel_waiting(conn: sqlite3.Connection) -> int:
    """Delete every job not yet synced that needs nothing from the user. Return the count."""
    cursor = conn.execute("DELETE FROM jobs WHERE status IN ('pending', 'ready')")
    conn.commit()
    return cursor.rowcount


def ban(conn: sqlite3.Connection, app_id: int, name: str | None = None) -> None:
    """Hide a Steam app from future imports and drop its unfinished jobs."""
    with conn:
        conn.execute(
            "INSERT INTO banned_apps (appid, name) VALUES (?, ?)"
            " ON CONFLICT (appid) DO UPDATE SET name = COALESCE(excluded.name, name)",
            (app_id, name),
        )
        rows = conn.execute(
            "SELECT id, title FROM jobs WHERE status NOT IN ('running', 'done')"
        ).fetchall()
        doomed = [(r["id"],) for r in rows if steam_app_id(r["title"]) == str(app_id)]
        conn.executemany("DELETE FROM jobs WHERE id = ? AND status != 'running'", doomed)


def unban(conn: sqlite3.Connection, app_id: int) -> bool:
    cursor = conn.execute("DELETE FROM banned_apps WHERE appid = ?", (app_id,))
    conn.commit()
    return cursor.rowcount == 1


def banned(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Banned Steam apps, newest first."""
    rows = conn.execute("SELECT appid, name FROM banned_apps ORDER BY created_at DESC, appid")
    return [dict(row) for row in rows]


def retry(conn: sqlite3.Connection, job_id: int) -> bool:
    """Put a failed job back in the queue. Return False if it is not a failed job."""
    cursor = conn.execute(
        "UPDATE jobs SET status = 'pending', error = NULL WHERE id = ? AND status = 'failed'",
        (job_id,),
    )
    conn.commit()
    return cursor.rowcount == 1


def count_by_status(conn: sqlite3.Connection) -> dict[str, int]:
    """Return how many jobs exist per status."""
    rows = conn.execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status").fetchall()
    return {row["status"]: row["n"] for row in rows}
