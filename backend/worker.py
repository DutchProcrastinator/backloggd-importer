"""Single import worker: drains pending jobs one at a time, rate-limited between games.

Run with `python -m backend.worker`. The browser step is injected as `handler`, so the
loop stays testable without Playwright.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx

from backend import queue
from backend.backloggd import BackloggdBrowser
from backend.igdb import IGDBClient

log = logging.getLogger(__name__)
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

Handler = Callable[[str, str], Awaitable[None]]


async def process_next(conn: sqlite3.Connection, handler: Handler) -> bool:
    """Process one pending job. Return False when the queue has nothing pending."""
    row = queue.claim_next(conn)
    if row is None:
        return False
    job_id, title = int(row["id"]), str(row["title"])
    try:
        await handler(title, str(row["play_status"]))
    except Exception as exc:
        log.exception("job %s failed: %s", job_id, title)
        # First line only: Playwright errors carry a long call log.
        reason = str(exc).strip().split("\n")[0][:300] or type(exc).__name__
        queue.set_status(conn, job_id, "failed", reason)
    else:
        queue.set_status(conn, job_id, "done")
    return True


async def run_worker(
    conn: sqlite3.Connection,
    handler: Handler,
    *,
    delay_seconds: float = 1.5,
    idle_seconds: float = 2.0,
    stop: asyncio.Event | None = None,
) -> None:
    """Drain the queue until `stop` is set. Waits `delay_seconds` between games."""
    stop = stop or asyncio.Event()
    while not stop.is_set():
        if await process_next(conn, handler):
            try:
                await asyncio.wait_for(stop.wait(), timeout=delay_seconds)
            except TimeoutError:
                pass
        else:
            try:
                await asyncio.wait_for(stop.wait(), timeout=idle_seconds)
            except TimeoutError:
                pass


def make_import_handler(igdb_client: IGDBClient, browser: BackloggdBrowser) -> Handler:
    """Build the real job handler: title -> IGDB match -> set status on Backloggd."""

    async def handle(title: str, play_status: str) -> None:
        match = await igdb_client.find_game(title)
        if match is None:
            raise LookupError(f"no IGDB match for {title!r}")
        changed = await browser.set_status(match.backloggd_url, play_status)
        outcome = "set" if changed else "already set"
        log.info("%s %s on %s", play_status, outcome, match.backloggd_url)

    return handle


def load_env(path: Path) -> None:
    """Load KEY=VALUE lines from a .env file into os.environ without overriding existing keys."""
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


async def main_async(db_path: Path | None = None) -> None:
    """Run the worker: one browser, one IGDB client, drain the queue until interrupted."""
    load_env(ENV_FILE)
    conn = queue.connect(db_path) if db_path else queue.connect()
    try:
        async with httpx.AsyncClient(timeout=20) as http:
            igdb_client = IGDBClient(
                os.environ["IGDB_CLIENT_ID"], os.environ["IGDB_CLIENT_SECRET"], http
            )
            async with BackloggdBrowser(headless=True) as browser:
                recovered = queue.requeue_running(conn)
                if recovered:
                    log.info("requeued %s job(s) left running by a previous crash", recovered)
                await run_worker(conn, make_import_handler(igdb_client, browser))
    finally:
        conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main_async())
