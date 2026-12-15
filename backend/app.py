"""FastAPI app for the Backloggd importer. Bind to 127.0.0.1 only (no auth)."""

from __future__ import annotations

import logging
import os
import sqlite3
import time
from collections.abc import AsyncIterator, Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from backend import queue
from backend.config import load_env
from backend.igdb import IGDBClient
from backend.steam import (
    SteamClient,
    SteamError,
    count_package_links,
    linked_app_ids,
    low_review,
    store_items,
)

app = FastAPI(title="Backloggd Importer")
log = logging.getLogger(__name__)
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


class Target(BaseModel):
    """What to do with a game on Backloggd: a status, a list, or both."""

    status: Literal["Played", "Playing", "Backlog", "Wishlist"] | None = "Played"
    list_name: str | None = Field(default=None, max_length=200)
    # Jobs sharing a batch are summed up together ("added 6 of 8").
    batch: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def something_to_do(self) -> Self:
        self.list_name = (self.list_name or "").strip() or None
        if self.status is None and self.list_name is None:
            raise ValueError("choose a status, a list, or both")
        return self


class JobIn(Target):
    title: str = Field(min_length=1, max_length=300)


class SteamGameIn(BaseModel):
    appid: int = Field(gt=0)
    name: str | None = Field(default=None, max_length=300)
    dlc: bool = False


class SteamImportIn(Target):
    games: list[SteamGameIn] = Field(min_length=1, max_length=20000)
    only_new: bool = False


class BanIn(BaseModel):
    appid: int = Field(gt=0)
    name: str | None = Field(default=None, max_length=300)


class SettingsIn(BaseModel):
    """0 switches a warning off."""

    max_steam_score: int = Field(ge=0, le=9)
    min_backloggd_rating: float = Field(ge=0, le=5)
    import_dlc: int = Field(ge=0, le=1)


class LinksIn(BaseModel):
    text: str = Field(min_length=1, max_length=5_000_000)


class SteamPreviewIn(BaseModel):
    profile: str = Field(min_length=1, max_length=200)
    source: Literal["library", "wishlist"]


class ResolveIn(BaseModel):
    """Either pick one of the job's candidates (slug) or replace its title."""

    slug: str | None = None
    title: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def exactly_one(self) -> Self:
        if bool(self.slug) == bool(self.title and self.title.strip()):
            raise ValueError("send exactly one of slug or title")
        return self


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = queue.connect()
    try:
        yield conn
    finally:
        conn.close()


async def get_http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(timeout=20) as http:
        yield http


def get_steam(http: Annotated[httpx.AsyncClient, Depends(get_http)]) -> SteamClient:
    load_env()
    key = os.environ.get("STEAM_API_KEY")
    if not key:
        raise HTTPException(status_code=503, detail="STEAM_API_KEY is not set in .env")
    return SteamClient(key, http)


def get_igdb(
    http: Annotated[httpx.AsyncClient, Depends(get_http)],
) -> IGDBClient | None:
    """IGDB is only used to name wishlist entries, so it is optional here."""
    load_env()
    client_id = os.environ.get("IGDB_CLIENT_ID")
    secret = os.environ.get("IGDB_CLIENT_SECRET")
    return IGDBClient(client_id, secret, http) if client_id and secret else None


@app.get("/api/status")
def status(conn: Annotated[sqlite3.Connection, Depends(get_conn)]) -> dict[str, Any]:
    """Health check plus queue counts per status."""
    return {"ok": True, "queue": queue.count_by_status(conn)}


@app.post("/api/jobs", status_code=201)
def create_job(
    body: JobIn,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, Any]:
    """Enqueue a game title as a pending import job."""
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="title must not be blank")
    play_status = body.status or ""
    job_id = queue.enqueue(conn, title, play_status, body.list_name, body.batch)
    return {
        "id": job_id,
        "title": title,
        "play_status": play_status,
        "list_name": body.list_name,
        "status": "pending",
    }


@app.post("/api/steam/preview")
async def steam_preview(
    body: SteamPreviewIn,
    steam: Annotated[SteamClient, Depends(get_steam)],
    igdb: Annotated[IGDBClient | None, Depends(get_igdb)],
    http: Annotated[httpx.AsyncClient, Depends(get_http)],
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, Any]:
    """List a Steam library or wishlist. Nothing is queued."""
    try:
        steam_id = await steam.resolve_steam_id(body.profile)
        if body.source == "library":
            games = await steam.owned_games(steam_id)
        else:
            games = await steam.wishlist(steam_id)
    except SteamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    hidden = {row["appid"] for row in queue.banned(conn)}
    shown = [g for g in games if g.appid not in hidden]
    names = await _names([g.appid for g in shown if not g.name], igdb)
    missing = {g.appid for g in shown if not g.name and g.appid not in names}
    store = await store_items(http, [g.appid for g in shown])
    settings = queue.get_settings(conn)
    max_score = int(settings["max_steam_score"])
    listed = []
    for g in shown:
        item = store.get(g.appid)
        listed.append(
            {
                **asdict(g),
                "name": g.name or names.get(g.appid) or (item.name if item else None),
                "known": g.appid not in missing,
                "dlc": bool(item and item.is_dlc),
                "low_review": low_review(item, max_score),
                "early_access": bool(item and item.early_access),
            }
        )
    return {"games": listed, "banned": len(games) - len(shown)}


async def _names(app_ids: list[int], igdb: IGDBClient | None) -> dict[int, str]:
    """Display names from IGDB. A game without one is still importable by its ID."""
    if not app_ids or igdb is None:
        return {}
    try:
        return await igdb.names_by_steam_ids(app_ids)
    except httpx.HTTPError:
        log.warning("could not look up game names in IGDB")
        return {}


@app.post("/api/steam/links")
async def steam_links(
    body: LinksIn,
    igdb: Annotated[IGDBClient | None, Depends(get_igdb)],
    http: Annotated[httpx.AsyncClient, Depends(get_http)],
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, Any]:
    """List the Steam games linked from a pasted or saved web page. Nothing is queued."""
    linked = linked_app_ids(body.text)
    hidden = {row["appid"] for row in queue.banned(conn)}
    app_ids = [i for i in linked if i not in hidden]
    names = await _names(app_ids, igdb)
    store = await store_items(http, app_ids)
    settings = queue.get_settings(conn)
    max_score = int(settings["max_steam_score"])
    games = []
    for i in app_ids:
        item = store.get(i)
        games.append(
            {
                "appid": i,
                "name": names.get(i) or (item.name if item else None),
                "playtime_minutes": None,
                "known": i in names,
                "dlc": bool(item and item.is_dlc),
                "low_review": low_review(item, max_score),
                "early_access": bool(item and item.early_access),
            }
        )
    return {
        "games": games,
        "packages": count_package_links(body.text),
        "banned": len(linked) - len(app_ids),
    }


@app.post("/api/steam/import", status_code=201)
def steam_import(
    body: SteamImportIn,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, int]:
    """Queue the chosen Steam games, matched later by app ID."""
    hidden = {row["appid"] for row in queue.banned(conn)}
    import_dlc = bool(queue.get_settings(conn)["import_dlc"])
    games = [
        (f"steam:{g.appid}", g.name)
        for g in body.games
        if g.appid not in hidden and (import_dlc or not g.dlc)
    ]
    added = queue.enqueue_games(
        conn,
        games,
        body.status or "",
        body.list_name,
        only_new=body.only_new,
        batch=body.batch,
    )
    return {"added": added, "skipped": len(games) - added}


@app.get("/api/jobs")
def get_jobs(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> list[dict[str, Any]]:
    """The newest jobs, for the web UI."""
    return queue.list_jobs(conn)


@app.post("/api/jobs/{job_id}/retry")
def retry_job(
    job_id: int,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, Any]:
    """Queue a failed job again."""
    if not queue.retry(conn, job_id):
        raise HTTPException(status_code=409, detail="only a failed job can be retried")
    return {"id": job_id, "status": "pending"}


@app.post("/api/jobs/{job_id}/resolve")
def resolve_job(
    job_id: int,
    body: ResolveIn,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, Any]:
    """Answer a job that needs input, then queue it again."""
    if body.slug:
        applied = queue.choose_candidate(conn, job_id, body.slug)
    else:
        applied = queue.correct_title(conn, job_id, (body.title or "").strip())
    if not applied:
        raise HTTPException(status_code=409, detail="job cannot be resolved that way")
    return {"id": job_id, "status": "pending"}


@app.delete("/api/jobs/{job_id}")
def remove_job(
    job_id: int,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, int]:
    """Drop a job from the queue. Nothing changes on Backloggd."""
    if not queue.remove(conn, job_id):
        raise HTTPException(
            status_code=409, detail="job is being imported or no longer exists"
        )
    return {"id": job_id}


@app.post("/api/jobs/cancel-waiting")
def cancel_waiting(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, int]:
    """Drop all pending and ready jobs, to undo a large mistaken import."""
    return {"removed": queue.cancel_waiting(conn)}


@app.post("/api/jobs/clear")
def clear_queue(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, int]:
    """Empty the queue list. Running and stuck jobs stay."""
    return {"removed": queue.clear(conn)}


@app.get("/api/lists")
def get_lists(conn: Annotated[sqlite3.Connection, Depends(get_conn)]) -> dict[str, Any]:
    """The cached names of your Backloggd lists, for suggestions. The worker keeps them fresh."""
    names, fetched_at = queue.cached_list_names(conn)
    return {"names": names, "fetched_at": fetched_at}


@app.post("/api/lists/refresh", status_code=202)
def refresh_lists(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, bool]:
    """Ask the worker to re-read the list names. Needs the worker running."""
    queue.request_list_refresh(conn)
    return {"requested": True}


@app.get("/api/banned")
def get_banned(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> list[dict[str, Any]]:
    return queue.banned(conn)


@app.post("/api/banned", status_code=201)
def ban_app(
    body: BanIn,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, int]:
    queue.ban(conn, body.appid, body.name)
    return {"appid": body.appid}


@app.delete("/api/banned/{app_id}")
def unban_app(
    app_id: int,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, int]:
    if not queue.unban(conn, app_id):
        raise HTTPException(status_code=404, detail="that app is not banned")
    return {"appid": app_id}


@app.post("/api/jobs/{job_id}/approve")
def approve_job(
    job_id: int,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, Any]:
    """Import a low-rated game anyway."""
    if not queue.approve(conn, job_id):
        raise HTTPException(
            status_code=409, detail="that job is not waiting for approval"
        )
    return {"id": job_id, "status": "pending"}


@app.get("/api/summary")
def get_summary(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, int]:
    return queue.batch_summary(conn)


@app.get("/api/settings")
def get_settings(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, float]:
    return queue.get_settings(conn)


@app.put("/api/settings")
def put_settings(
    body: SettingsIn,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, float]:
    queue.save_settings(conn, body.model_dump())
    return queue.get_settings(conn)


# Pinged without credentials: any answer short of a server error means the service is up.
SERVICES = {
    "steam": "https://api.steampowered.com/ISteamWebAPIUtil/GetServerInfo/v1/",
    "igdb": "https://api.igdb.com/v4/games",
    "backloggd": "https://www.backloggd.com/",
}
HEALTH_TTL = 20.0
_health: dict[
    str, tuple[float, bool, int | None]
] = {}  # service -> (checked at, online, ms)


@app.get("/api/health/{service}")
async def health(
    service: Literal["steam", "igdb", "backloggd"],
    http: Annotated[httpx.AsyncClient, Depends(get_http)],
) -> dict[str, bool | int | None]:
    """Whether a service answers, and how many ms the ping took. Cached briefly."""
    cached = _health.get(service)
    if cached and time.monotonic() - cached[0] < HEALTH_TTL:
        return {"online": cached[1], "ms": cached[2]}
    started = time.perf_counter()
    try:
        response = await http.get(SERVICES[service], timeout=8, follow_redirects=True)
        online = response.status_code < 500
    except httpx.HTTPError:
        online = False
    ms = round((time.perf_counter() - started) * 1000) if online else None
    _health[service] = (time.monotonic(), online, ms)
    return {"online": online, "ms": ms}


# Mounted last so the API routes take precedence. Present only after `npm run build`.
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app:app", host="127.0.0.1", port=8787)
