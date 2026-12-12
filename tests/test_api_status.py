"""Tests for GET /api/status. Uses a temporary SQLite file, never the real queue."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import queue
from backend.app import app, get_conn


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    db_path = tmp_path / "test.sqlite3"

    def override_conn() -> Iterator[sqlite3.Connection]:
        conn = queue.connect(db_path)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_conn] = override_conn
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_status_empty_queue(client: TestClient) -> None:
    response = client.get("/api/status")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "queue": {}}


def test_status_counts_jobs_by_status(client: TestClient, tmp_path: Path) -> None:
    conn = queue.connect(tmp_path / "test.sqlite3")
    conn.execute("INSERT INTO jobs (title) VALUES ('A'), ('B')")
    conn.execute("INSERT INTO jobs (title, status) VALUES ('C', 'done')")
    conn.commit()
    conn.close()

    response = client.get("/api/status")
    assert response.json() == {"ok": True, "queue": {"pending": 2, "done": 1}}
