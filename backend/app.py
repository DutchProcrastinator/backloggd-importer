"""FastAPI app for the Backloggd importer. Bind to 127.0.0.1 only (no auth)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import Depends, FastAPI

from backend import queue

app = FastAPI(title="Backloggd Importer")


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


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app:app", host="127.0.0.1", port=8787)
