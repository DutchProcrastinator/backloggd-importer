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
from dataclasses import asdict, dataclass
from enum import Enum, auto
from pathlib import Path

import httpx

from backend import queue
from backend.backloggd import (
    BackloggdBrowser,
    BackloggdOfflineError,
    BackloggdSessionError,
)
from backend.config import load_env
from backend.igdb import BACKLOGGD_GAME_URL, IGDBClient, Lookup, steam_app_id
from backend.steam import StoreItem, low_review, store_items

log = logging.getLogger(__name__)
OFFLINE_REASON = "Backloggd unreachable; will retry"


class Outcome(Enum):
    IDLE = auto()
    PROCESSED = auto()
    OFFLINE = auto()


Resolver = Callable[[str], Awaitable[Lookup]]
Store = Callable[[list[int]], Awaitable[dict[int, StoreItem]]]


@dataclass(frozen=True)
class Synced:
    outcome: (
        str  # added, already (nothing to change) or skipped (left alone on purpose)
    )
    note: str | None = None


# (slug, play_status, list_name, only_new) -> what happened
Syncer = Callable[[str, str, str | None, bool], Awaitable[Synced | None]]
# (slug, title, play_status, only_new) -> why the user should confirm first, if they should
Check = Callable[[str, str, str, bool], Awaitable[str | None]]
ALREADY = {
    "Played": "already marked Played",
    "Playing": "already marked Playing",
    "Backlog": "already in your Backlog",
    "Wishlist": "already on your Wishlist",
}


async def process_next(
    conn: sqlite3.Connection,
    resolve: Resolver,
    sync: Syncer,
    *,
    online: bool = True,
    check: Check | None = None,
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
                reason = found.reason or (
                    "pick a game or correct the title"
                    if found.candidates
                    else "no IGDB match"
                )
                candidates = [asdict(c) for c in found.candidates]
                queue.set_needs_input(conn, job_id, candidates, reason, found.name)
                return Outcome.PROCESSED
            slug = found.match.slug
            queue.set_slug(conn, job_id, slug, found.match.name)
        if not online:
            queue.set_status(conn, job_id, "ready", OFFLINE_REASON)
            return Outcome.PROCESSED
        if check is not None and not row["force"]:
            warning = await check(
                str(slug), title, str(row["play_status"]), bool(row["only_new"])
            )
            if warning:
                queue.hold(conn, job_id, warning)
                return Outcome.PROCESSED
        synced = await sync(
            str(slug), str(row["play_status"]), row["list_name"], bool(row["only_new"])
        )
    except BackloggdOfflineError as exc:
        log.warning(
            "job %s waits, Backloggd is unreachable: %s", job_id, _first_line(exc)
        )
        queue.set_status(conn, job_id, "ready", OFFLINE_REASON)
        return Outcome.OFFLINE
    except Exception as exc:
        log.exception("job %s failed: %s", job_id, title)
        queue.set_status(conn, job_id, "failed", _first_line(exc))
    else:
        queue.set_done(
            conn, job_id, *((synced.outcome, synced.note) if synced else (None, None))
        )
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
    check: Check | None = None,
    refresh_lists: Callable[[], Awaitable[None]] | None = None,
) -> None:
    """Drain the queue until `stop` is set. Waits `delay_seconds` between games.

    After Backloggd turns out to be unreachable, new jobs are still matched, and
    syncing is tried again after `offline_seconds`. Cached list names are refreshed
    between games when they are due.
    """
    stop = stop or asyncio.Event()
    loop = asyncio.get_running_loop()
    offline_until = 0.0
    while not stop.is_set():
        if refresh_lists is not None and queue.lists_due(conn):
            await refresh_lists()
        online = loop.time() >= offline_until
        outcome = await process_next(conn, resolve, sync, online=online, check=check)
        if outcome is Outcome.OFFLINE:
            offline_until = loop.time() + offline_seconds
        pause = idle_seconds if outcome is Outcome.IDLE else delay_seconds
        try:
            await asyncio.wait_for(stop.wait(), timeout=pause)
        except TimeoutError:
            pass


async def describe_unlinked(
    igdb_client: IGDBClient, store: Store, app_id: int, *, allow_dlc: bool = False
) -> Lookup:
    """For a Steam app IGDB has no link for: its Steam name, a DLC warning and suggestions.

    Nothing is matched automatically: the suggestions come from names alone.
    """
    item = (await store([app_id])).get(app_id)
    if item is None:
        return Lookup(None, reason="IGDB and the Steam store don't know this app")
    titles = [item.name]
    reason = "not linked on IGDB; pick a game or correct the title"
    if item.is_dlc and not allow_dlc:
        parent = None
        if item.parent_appid:
            parent = (await store([item.parent_appid])).get(item.parent_appid)
        if parent:
            titles.append(parent.name)
        of = f" for {parent.name}" if parent else ""
        reason = f"Probably unwanted: Steam lists this as DLC{of}"
    return Lookup(
        None, await igdb_client.suggest(titles), name=item.name, reason=reason
    )


def make_rating_check(
    conn: sqlite3.Connection,
    igdb_client: IGDBClient,
    browser: BackloggdBrowser,
    store: Store,
) -> Check:
    """Hold low-rated games, and warn about them, before anything is changed.

    Early Access is not a reason to hold a game; the import preview only shows it.
    """

    async def steam_warnings(slug: str, title: str, max_score: int) -> list[str]:
        try:
            app_id = steam_app_id(title)
            number = int(app_id) if app_id else await igdb_client.steam_id_for(slug)
            item = (await store([number])).get(number) if number else None
        except httpx.HTTPError as exc:
            log.warning("could not look up Steam details: %s", type(exc).__name__)
            return []
        found = []
        label = low_review(item, max_score)
        if label:
            found.append(f"Steam reviews are {label}")
        return found

    async def check(
        slug: str, title: str, play_status: str, only_new: bool
    ) -> str | None:
        settings = queue.get_settings(conn)
        max_score = int(settings["max_steam_score"])
        min_rating = settings["min_backloggd_rating"]
        warnings = []
        if max_score:
            warnings = await steam_warnings(slug, title, max_score)
        # Backloggd is only loaded if its rating counts, or there is a warning to confirm.
        if not warnings and not min_rating:
            return None
        rating, active = await browser.inspect(BACKLOGGD_GAME_URL.format(slug=slug))
        # Nothing would change, so there is nothing to warn about.
        if play_status in active or (only_new and {"Played", "Playing"} & set(active)):
            return None
        if min_rating and rating is not None and rating < min_rating:
            warnings.insert(
                0, f"Backloggd rating {rating:.1f} (your minimum is {min_rating:g})"
            )
        return "Check before adding: " + "; ".join(warnings) if warnings else None

    return check


def make_import_handlers(
    igdb_client: IGDBClient,
    browser: BackloggdBrowser,
    store: Store | None = None,
    conn: sqlite3.Connection | None = None,
) -> tuple[Resolver, Syncer]:
    """Build the real steps: title -> IGDB match, and slug -> status and list on Backloggd."""

    async def resolve(title: str) -> Lookup:
        found = await igdb_client.find_game(title)
        app_id = steam_app_id(title)
        if found.match is None and app_id is not None and store is not None:
            allow_dlc = bool(
                conn is not None and queue.get_settings(conn)["import_dlc"]
            )
            return await describe_unlinked(
                igdb_client, store, int(app_id), allow_dlc=allow_dlc
            )
        return found

    async def sync(
        slug: str, play_status: str, list_name: str | None, only_new: bool
    ) -> Synced:
        url = BACKLOGGD_GAME_URL.format(slug=slug)
        notes: list[str] = []
        added = skipped = False
        if play_status:
            unless = ("Played", "Playing") if only_new else ()
            changed = await browser.set_status(url, play_status, unless)
            if isinstance(changed, str):
                skipped = True
                notes.append(f"already {changed}, not added to {play_status}")
            elif changed:
                added = True
                log.info("%s set on %s", play_status, url)
            else:
                notes.append(ALREADY[play_status])
        if list_name:
            if await browser.add_to_list(url, list_name):
                added = True
                log.info("added to list %r: %s", list_name, url)
            else:
                notes.append(f"already on list {list_name}")
        note = "; ".join(notes) or None
        if note:
            log.info("%s: %s", url, note)
        return Synced("added" if added else "skipped" if skipped else "already", note)

    return resolve, sync


def make_list_refresh(
    conn: sqlite3.Connection, browser: BackloggdBrowser
) -> Callable[[], Awaitable[None]]:
    """Read the account's list names into the cache. A failure is logged and retried in a day."""

    async def refresh() -> None:
        try:
            names = await browser.list_names()
        except BackloggdSessionError as exc:
            log.warning("could not read list names: %s", exc)
            queue.save_list_names(conn, None)
            return
        queue.save_list_names(conn, names)
        log.info("cached %s list name(s)", len(names))

    return refresh


async def main_async(db_path: Path | None = None) -> None:
    """Run the worker: one browser, one IGDB client, drain the queue until interrupted."""
    load_env()
    conn = queue.connect(db_path) if db_path else queue.connect()
    try:
        async with httpx.AsyncClient(timeout=20) as http:
            igdb_client = IGDBClient(
                os.environ["IGDB_CLIENT_ID"], os.environ["IGDB_CLIENT_SECRET"], http
            )
            async with BackloggdBrowser(headless=True) as browser:
                recovered = queue.requeue_running(conn)
                if recovered:
                    log.info(
                        "requeued %s job(s) left running by a previous crash", recovered
                    )

                def store(ids: list[int]) -> Awaitable[dict[int, StoreItem]]:
                    return store_items(http, ids)

                await run_worker(
                    conn,
                    *make_import_handlers(igdb_client, browser, store, conn),
                    check=make_rating_check(conn, igdb_client, browser, store),
                    refresh_lists=make_list_refresh(conn, browser),
                )
    finally:
        conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main_async())
