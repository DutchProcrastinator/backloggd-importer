"""FastAPI app for the Backloggd importer. Bind to 127.0.0.1 only (no auth)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from backend import queue

app = FastAPI(title="Backloggd Importer")
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


class JobIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    status: Literal["Played", "Playing", "Backlog", "Wishlist"] | None = "Played"
    list_name: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def something_to_do(self) -> Self:
        self.list_name = (self.list_name or "").strip() or None
        if self.status is None and self.list_name is None:
            raise ValueError("choose a status, a list, or both")
        return self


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
    job_id = queue.enqueue(conn, title, play_status, body.list_name)
    return {
        "id": job_id,
        "title": title,
        "play_status": play_status,
        "list_name": body.list_name,
        "status": "pending",
    }


@app.get("/api/jobs")
def get_jobs(conn: Annotated[sqlite3.Connection, Depends(get_conn)]) -> list[dict[str, Any]]:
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


# Mounted last so the API routes take precedence. Present only after `npm run build`.
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app:app", host="127.0.0.1", port=8787)
