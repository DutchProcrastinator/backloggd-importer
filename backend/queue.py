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
    batch TEXT,
    outcome TEXT,
    held INTEGER NOT NULL DEFAULT 0,
    force INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value REAL NOT NULL);
-- Cached names of the account's Backloggd lists. The lists themselves are not stored.
CREATE TABLE IF NOT EXISTS list_names (name TEXT PRIMARY KEY, position INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS list_cache_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    fetched_at TEXT,
    attempted_at TEXT,
    refresh_requested INTEGER NOT NULL DEFAULT 0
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
        conn.execute(
            "ALTER TABLE jobs ADD COLUMN play_status TEXT NOT NULL DEFAULT 'Played'"
        )
        conn.commit()
    if "only_new" not in columns:
        conn.execute("ALTER TABLE jobs ADD COLUMN only_new INTEGER NOT NULL DEFAULT 0")
        conn.commit()
    for column in ("held", "force"):
        if column not in columns:
            conn.execute(
                f"ALTER TABLE jobs ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0"
            )
            conn.commit()
    for column in (
        "error",
        "slug",
        "candidates",
        "list_name",
        "name",
        "batch",
        "outcome",
    ):
        if column not in columns:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT")
            conn.commit()


def enqueue(
    conn: sqlite3.Connection,
    title: str,
    play_status: str = "Played",
    list_name: str | None = None,
    batch: str | None = None,
) -> int:
    """Insert a pending job and return its id. An empty `play_status` leaves the status alone."""
    cursor = conn.execute(
        "INSERT INTO jobs (title, play_status, list_name, batch) VALUES (?, ?, ?, ?)",
        (title, play_status, list_name, batch),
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
    batch: str | None = None,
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
                INSERT INTO jobs (title, name, play_status, list_name, only_new, batch)
                SELECT ?1, ?2, ?3, ?4, ?5, ?6 WHERE NOT EXISTS (
                    SELECT 1 FROM jobs WHERE title = ?1 AND play_status = ?3 AND list_name IS ?4
                )
                """,
                (title, name, play_status, list_name, only_new, batch),
            ).rowcount
    return added


def claim_next(
    conn: sqlite3.Connection, *, include_ready: bool = True
) -> sqlite3.Row | None:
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
        RETURNING id, title, play_status, list_name, slug, only_new, force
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
    conn.execute(
        "UPDATE jobs SET status = ?, error = ? WHERE id = ?", (status, error, job_id)
    )
    conn.commit()


def set_done(
    conn: sqlite3.Connection, job_id: int, outcome: str | None, note: str | None = None
) -> None:
    """Record a synced job. `outcome` is added, already or skipped."""
    conn.execute(
        "UPDATE jobs SET status = 'done', outcome = ?, error = ? WHERE id = ?",
        (outcome, note, job_id),
    )
    conn.commit()


def hold(conn: sqlite3.Connection, job_id: int, warning: str) -> None:
    """Park a matched job until the user approves or removes it."""
    conn.execute(
        "UPDATE jobs SET status = 'needs_input', held = 1, error = ? WHERE id = ?",
        (warning, job_id),
    )
    conn.commit()


def approve(conn: sqlite3.Connection, job_id: int) -> bool:
    """Queue a held job, without checking its ratings again. False if it is not held."""
    cursor = conn.execute(
        "UPDATE jobs SET status = 'pending', held = 0, force = 1, error = NULL"
        " WHERE id = ? AND status = 'needs_input' AND held",
        (job_id,),
    )
    conn.commit()
    return cursor.rowcount == 1


# 0 switches a warning off. The Backloggd rating costs a page load per game, so it is opt-in.
DEFAULT_SETTINGS: dict[str, float] = {
    "max_steam_score": 4,  # Mostly Negative or worse
    "min_backloggd_rating": 0,
    "import_dlc": 0,  # off: Steam DLC is left out of imports unless switched on
}


def get_settings(conn: sqlite3.Connection) -> dict[str, float]:
    saved = {
        row["key"]: row["value"]
        for row in conn.execute("SELECT key, value FROM settings")
    }
    return {key: saved.get(key, default) for key, default in DEFAULT_SETTINGS.items()}


def save_settings(conn: sqlite3.Connection, values: dict[str, float]) -> None:
    with conn:
        conn.executemany(
            "INSERT INTO settings (key, value) VALUES (?, ?)"
            " ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            list(values.items()),
        )


def batch_summary(conn: sqlite3.Connection) -> dict[str, int]:
    """Counts for the most recently queued import."""
    row = conn.execute(
        """
        SELECT COUNT(*) AS total,
            COALESCE(SUM(outcome = 'added'), 0) AS added,
            COALESCE(SUM(outcome IN ('already', 'skipped')), 0) AS already,
            COALESCE(SUM(status IN ('pending', 'ready', 'running')), 0) AS waiting,
            COALESCE(SUM(status IN ('needs_input', 'failed')), 0) AS attention
        FROM jobs
        WHERE batch = (SELECT batch FROM jobs WHERE batch IS NOT NULL ORDER BY id DESC LIMIT 1)
        """
    ).fetchone()
    return dict(row)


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
        UPDATE jobs SET status = 'pending', slug = ?, candidates = NULL, error = NULL, force = 0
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
        UPDATE jobs SET status = 'pending', title = ?, name = NULL, slug = NULL, candidates = NULL,
            error = NULL, held = 0, force = 0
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
        "SELECT id, title, name, play_status, list_name, status, error, outcome, candidates, held,"
        " created_at"
        " FROM jobs WHERE status IN ('needs_input', 'failed')"
        " OR id IN (SELECT id FROM jobs ORDER BY id DESC LIMIT ?)"
        " ORDER BY id DESC",
        (limit,),
    ).fetchall()
    jobs = []
    for row in rows:
        app_id = steam_app_id(row["title"])
        candidates = json.loads(row["candidates"] or "[]")
        job = {**dict(row), "candidates": candidates, "held": bool(row["held"])}
        jobs.append({**job, "appid": app_id and int(app_id)})
    return jobs


def remove(conn: sqlite3.Connection, job_id: int) -> bool:
    """Delete a job. False if it does not exist or the worker is busy with it."""
    cursor = conn.execute(
        "DELETE FROM jobs WHERE id = ? AND status != 'running'", (job_id,)
    )
    conn.commit()
    return cursor.rowcount == 1


def cancel_waiting(conn: sqlite3.Connection) -> int:
    """Delete every job not yet synced that needs nothing from the user. Return the count."""
    cursor = conn.execute("DELETE FROM jobs WHERE status IN ('pending', 'ready')")
    conn.commit()
    return cursor.rowcount


def clear(conn: sqlite3.Connection) -> int:
    """Delete every job in the queue list except running and stuck ones. Return the count."""
    cursor = conn.execute(
        "DELETE FROM jobs WHERE status IN ('pending', 'ready', 'done')"
    )
    conn.commit()
    return cursor.rowcount


LIST_NAMES_MAX_AGE = "-1 day"


def cached_list_names(conn: sqlite3.Connection) -> tuple[list[str], str | None]:
    """The cached list names in Backloggd order, and when they were fetched."""
    names = [
        row["name"]
        for row in conn.execute("SELECT name FROM list_names ORDER BY position")
    ]
    row = conn.execute(
        "SELECT fetched_at FROM list_cache_state WHERE id = 1"
    ).fetchone()
    return names, row["fetched_at"] if row else None


def request_list_refresh(conn: sqlite3.Connection) -> None:
    """Ask the worker to fetch the list names at its next chance."""
    conn.execute(
        "INSERT INTO list_cache_state (id, refresh_requested) VALUES (1, 1)"
        " ON CONFLICT (id) DO UPDATE SET refresh_requested = 1"
    )
    conn.commit()


def lists_due(conn: sqlite3.Connection) -> bool:
    """True when the names were requested, or not tried in the last day."""
    row = conn.execute(
        "SELECT refresh_requested, attempted_at < datetime('now', ?) AS stale,"
        " attempted_at IS NULL AS never FROM list_cache_state WHERE id = 1",
        (LIST_NAMES_MAX_AGE,),
    ).fetchone()
    if row is None:
        return True
    return bool(row["refresh_requested"] or row["stale"] or row["never"])


def save_list_names(conn: sqlite3.Connection, names: list[str] | None) -> None:
    """Store freshly read list names. None records a failed attempt and keeps the old names."""
    with conn:
        if names is not None:
            conn.execute("DELETE FROM list_names")
            conn.executemany(
                "INSERT INTO list_names (name, position) VALUES (?, ?)",
                [(name, i) for i, name in enumerate(names)],
            )
        conn.execute(
            "INSERT INTO list_cache_state (id, fetched_at, attempted_at, refresh_requested)"
            " VALUES (1, CASE WHEN ? THEN datetime('now') END, datetime('now'), 0)"
            " ON CONFLICT (id) DO UPDATE SET"
            " fetched_at = CASE WHEN ? THEN datetime('now') ELSE fetched_at END,"
            " attempted_at = datetime('now'), refresh_requested = 0",
            (names is not None, names is not None),
        )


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
        conn.executemany(
            "DELETE FROM jobs WHERE id = ? AND status != 'running'", doomed
        )


def unban(conn: sqlite3.Connection, app_id: int) -> bool:
    cursor = conn.execute("DELETE FROM banned_apps WHERE appid = ?", (app_id,))
    conn.commit()
    return cursor.rowcount == 1


def banned(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Banned Steam apps, newest first."""
    rows = conn.execute(
        "SELECT appid, name FROM banned_apps ORDER BY created_at DESC, appid"
    )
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
    rows = conn.execute(
        "SELECT status, COUNT(*) AS n FROM jobs GROUP BY status"
    ).fetchall()
    return {row["status"]: row["n"] for row in rows}
