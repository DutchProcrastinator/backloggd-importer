"""Tests for POST /api/jobs."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend import queue


def test_create_job_enqueues_pending_title(client: TestClient, db_path: Path) -> None:
    response = client.post("/api/jobs", json={"title": "  Hades  "})
    assert response.status_code == 201
    assert response.json() == {"id": 1, "title": "Hades", "status": "pending"}

    conn = queue.connect(db_path)
    row = conn.execute("SELECT title, status FROM jobs WHERE id = 1").fetchone()
    conn.close()
    assert (row["title"], row["status"]) == ("Hades", "pending")


def test_create_job_rejects_blank_title(client: TestClient) -> None:
    assert client.post("/api/jobs", json={"title": "   "}).status_code == 422


def test_create_job_rejects_missing_title(client: TestClient) -> None:
    assert client.post("/api/jobs", json={}).status_code == 422
