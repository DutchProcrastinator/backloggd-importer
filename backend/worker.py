"""Single import worker: drains pending jobs one at a time, rate-limited between games.

The browser step is injected as `handler` so the loop stays testable without Playwright.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable

from backend import queue

log = logging.getLogger(__name__)

Handler = Callable[[str], Awaitable[None]]


async def process_next(conn: sqlite3.Connection, handler: Handler) -> bool:
    """Process one pending job. Return False when the queue has nothing pending."""
    row = queue.claim_next(conn)
    if row is None:
        return False
    job_id, title = int(row["id"]), str(row["title"])
    try:
        await handler(title)
    except Exception:
        log.exception("job %s failed: %s", job_id, title)
        queue.set_status(conn, job_id, "failed")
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
