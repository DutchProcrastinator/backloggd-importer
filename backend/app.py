"""FastAPI app for the Backloggd importer. Bind to 127.0.0.1 only (no auth)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import queue

app = FastAPI(title="Backloggd Importer")
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


class JobIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    status: Literal["Played", "Playing", "Backlog", "Wishlist"] = "Played"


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
    job_id = queue.enqueue(conn, title, body.status)
    return {"id": job_id, "title": title, "play_status": body.status, "status": "pending"}


@app.get("/api/jobs")
def get_jobs(conn: Annotated[sqlite3.Connection, Depends(get_conn)]) -> list[dict[str, Any]]:
    """The newest jobs, for the web UI."""
    return [dict(row) for row in queue.list_jobs(conn)]


@app.post("/api/jobs/{job_id}/retry")
def retry_job(
    job_id: int,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> dict[str, Any]:
    """Queue a failed job again."""
    if not queue.retry(conn, job_id):
        raise HTTPException(status_code=409, detail="only a failed job can be retried")
    return {"id": job_id, "status": "pending"}


# Mounted last so the API routes take precedence. Present only after `npm run build`.
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app:app", host="127.0.0.1", port=8787)
