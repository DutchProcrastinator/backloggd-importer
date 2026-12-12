"""Single import worker: drains pending jobs one at a time, rate-limited between games.

Run with `python -m backend.worker`. Matching and syncing are injected, so the loop
stays testable without IGDB or Playwright.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from enum import Enum, auto
from pathlib import Path

import httpx

from backend import queue
from backend.backloggd import BackloggdBrowser, BackloggdOfflineError
from backend.igdb import BACKLOGGD_GAME_URL, IGDBClient, Lookup

log = logging.getLogger(__name__)
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
OFFLINE_REASON = "Backloggd unreachable; will retry"


class Outcome(Enum):
    IDLE = auto()
    PROCESSED = auto()
    OFFLINE = auto()


Resolver = Callable[[str], Awaitable[Lookup]]
Syncer = Callable[[str, str, str | None], Awaitable[None]]


async def process_next(
    conn: sqlite3.Connection, resolve: Resolver, sync: Syncer, *, online: bool = True
) -> Outcome:
    """Match and sync one job. With `online=False`, only match and leave it `ready`."""
    row = queue.claim_next(conn, include_ready=online)
    if row is None:
        return Outcome.IDLE
    job_id, title = int(row["id"]), str(row["title"])
    try:
        slug = row["slug"]
        if slug is None:
            found = await resolve(title)
            if found.match is None:
                reason = "pick a game or correct the title" if found.candidates else "no IGDB match"
                queue.set_needs_input(conn, job_id, [asdict(c) for c in found.candidates], reason)
                return Outcome.PROCESSED
            slug = found.match.slug
            queue.set_slug(conn, job_id, slug)
        if not online:
            queue.set_status(conn, job_id, "ready", OFFLINE_REASON)
            return Outcome.PROCESSED
        await sync(str(slug), str(row["play_status"]), row["list_name"])
    except BackloggdOfflineError as exc:
        log.warning("job %s waits, Backloggd is unreachable: %s", job_id, _first_line(exc))
        queue.set_status(conn, job_id, "ready", OFFLINE_REASON)
        return Outcome.OFFLINE
    except Exception as exc:
        log.exception("job %s failed: %s", job_id, title)
        queue.set_status(conn, job_id, "failed", _first_line(exc))
    else:
        queue.set_status(conn, job_id, "done")
    return Outcome.PROCESSED


def _first_line(exc: Exception) -> str:
    """First line only: Playwright errors carry a long call log."""
    return str(exc).strip().split("\n")[0][:300] or type(exc).__name__


async def run_worker(
    conn: sqlite3.Connection,
    resolve: Resolver,
    sync: Syncer,
    *,
    delay_seconds: float = 1.5,
    idle_seconds: float = 2.0,
    offline_seconds: float = 60.0,
    stop: asyncio.Event | None = None,
) -> None:
    """Drain the queue until `stop` is set. Waits `delay_seconds` between games.

    After Backloggd turns out to be unreachable, new jobs are still matched, and
    syncing is tried again after `offline_seconds`.
    """
    stop = stop or asyncio.Event()
    loop = asyncio.get_running_loop()
    offline_until = 0.0
    while not stop.is_set():
        outcome = await process_next(conn, resolve, sync, online=loop.time() >= offline_until)
        if outcome is Outcome.OFFLINE:
            offline_until = loop.time() + offline_seconds
        pause = idle_seconds if outcome is Outcome.IDLE else delay_seconds
        try:
            await asyncio.wait_for(stop.wait(), timeout=pause)
        except TimeoutError:
            pass


def make_import_handlers(
    igdb_client: IGDBClient, browser: BackloggdBrowser
) -> tuple[Resolver, Syncer]:
    """Build the real steps: title -> IGDB match, and slug -> status and list on Backloggd."""

    async def sync(slug: str, play_status: str, list_name: str | None) -> None:
        url = BACKLOGGD_GAME_URL.format(slug=slug)
        if play_status:
            changed = await browser.set_status(url, play_status)
            log.info("%s %s on %s", play_status, "set" if changed else "already set", url)
        if list_name:
            added = await browser.add_to_list(url, list_name)
            log.info("%s %s list %r", url, "added to" if added else "already on", list_name)

    return igdb_client.find_game, sync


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
                await run_worker(conn, *make_import_handlers(igdb_client, browser))
    finally:
        conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main_async())
