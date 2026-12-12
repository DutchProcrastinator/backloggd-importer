"""Tests for GET /api/status."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend import queue


def test_status_empty_queue(client: TestClient) -> None:
    response = client.get("/api/status")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "queue": {}}


def test_status_counts_jobs_by_status(client: TestClient, db_path: Path) -> None:
    conn = queue.connect(db_path)
    conn.execute("INSERT INTO jobs (title) VALUES ('A'), ('B')")
    conn.execute("INSERT INTO jobs (title, status) VALUES ('C', 'done')")
    conn.commit()
    conn.close()

    response = client.get("/api/status")
    assert response.json() == {"ok": True, "queue": {"pending": 2, "done": 1}}
