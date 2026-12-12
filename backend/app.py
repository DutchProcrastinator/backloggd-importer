"""FastAPI app for the Backloggd importer. Bind to 127.0.0.1 only (no auth)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend import queue

app = FastAPI(title="Backloggd Importer")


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


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app:app", host="127.0.0.1", port=8787)
