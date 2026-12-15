"""Tests for POST /api/jobs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from backend import queue


def test_create_job_enqueues_pending_title(client: TestClient, db_path: Path) -> None:
    response = client.post("/api/jobs", json={"title": "  Hades  "})
    assert response.status_code == 201
    assert response.json() == {
        "id": 1,
        "title": "Hades",
        "play_status": "Played",
        "list_name": None,
        "status": "pending",
    }

    conn = queue.connect(db_path)
    row = conn.execute("SELECT title, status FROM jobs WHERE id = 1").fetchone()
    conn.close()
    assert (row["title"], row["status"]) == ("Hades", "pending")


def test_create_job_rejects_blank_title(client: TestClient) -> None:
    assert client.post("/api/jobs", json={"title": "   "}).status_code == 422


def test_create_job_rejects_missing_title(client: TestClient) -> None:
    assert client.post("/api/jobs", json={}).status_code == 422


def test_create_job_stores_requested_play_status(
    client: TestClient, db_path: Path
) -> None:
    response = client.post("/api/jobs", json={"title": "Hades", "status": "Backlog"})
    assert response.status_code == 201

    conn = queue.connect(db_path)
    row = queue.claim_next(conn)
    conn.close()
    assert row is not None and row["play_status"] == "Backlog"


def test_create_job_rejects_unknown_play_status(client: TestClient) -> None:
    response = client.post("/api/jobs", json={"title": "Hades", "status": "Beaten"})
    assert response.status_code == 422


def test_connect_adds_play_status_to_old_database(db_path: Path) -> None:
    old = sqlite3.connect(db_path)
    old.execute(
        "CREATE TABLE jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,"
        " status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL DEFAULT (datetime('now')))"
    )
    old.execute("INSERT INTO jobs (title) VALUES ('Celeste')")
    old.commit()
    old.close()

    conn = queue.connect(db_path)
    row = queue.claim_next(conn)
    conn.close()
    assert row is not None and (row["title"], row["play_status"]) == (
        "Celeste",
        "Played",
    )


def test_list_jobs_is_newest_first_with_failure_reason(
    client: TestClient, db_path: Path
) -> None:
    client.post("/api/jobs", json={"title": "Hades"})
    client.post("/api/jobs", json={"title": "Celeste", "status": "Backlog"})
    conn = queue.connect(db_path)
    queue.set_status(conn, 1, "failed", "no IGDB match")
    conn.close()

    jobs = client.get("/api/jobs").json()
    assert [(j["title"], j["play_status"], j["status"], j["error"]) for j in jobs] == [
        ("Celeste", "Backlog", "pending", None),
        ("Hades", "Played", "failed", "no IGDB match"),
    ]


def test_retry_requeues_only_failed_jobs(client: TestClient, db_path: Path) -> None:
    client.post("/api/jobs", json={"title": "Hades"})
    assert client.post("/api/jobs/1/retry").status_code == 409
    conn = queue.connect(db_path)
    queue.set_status(conn, 1, "failed", "boom")
    conn.close()

    assert client.post("/api/jobs/1/retry").status_code == 200
    job = client.get("/api/jobs").json()[0]
    assert (job["status"], job["error"]) == ("pending", None)


def _needs_input(db_path: Path) -> None:
    conn = queue.connect(db_path)
    queue.enqueue(conn, "Had")
    queue.set_needs_input(
        conn, 1, [{"name": "Hades", "slug": "hades--1", "year": 2020}], "pick"
    )
    conn.close()


def test_resolve_with_candidate_queues_the_chosen_game(
    client: TestClient, db_path: Path
) -> None:
    _needs_input(db_path)
    assert client.post("/api/jobs/1/resolve", json={"slug": "other"}).status_code == 409
    assert (
        client.post("/api/jobs/1/resolve", json={"slug": "hades--1"}).status_code == 200
    )

    conn = queue.connect(db_path)
    row = queue.claim_next(conn)
    conn.close()
    assert row is not None and row["slug"] == "hades--1"


def test_resolve_with_title_replaces_it(client: TestClient, db_path: Path) -> None:
    _needs_input(db_path)
    assert (
        client.post("/api/jobs/1/resolve", json={"title": " Hades "}).status_code == 200
    )
    job = client.get("/api/jobs").json()[0]
    assert (job["title"], job["status"], job["candidates"]) == ("Hades", "pending", [])
    # Already queued, so it cannot be resolved again.
    assert (
        client.post("/api/jobs/1/resolve", json={"title": "Celeste"}).status_code == 409
    )


def test_resolve_requires_exactly_one_answer(client: TestClient, db_path: Path) -> None:
    _needs_input(db_path)
    for body in ({}, {"title": "  "}, {"slug": "hades--1", "title": "Hades"}):
        assert client.post("/api/jobs/1/resolve", json=body).status_code == 422


def test_create_job_with_list_and_no_status(client: TestClient, db_path: Path) -> None:
    body = {"title": "Hades", "status": None, "list_name": " Test "}
    assert client.post("/api/jobs", json=body).status_code == 201
    job = client.get("/api/jobs").json()[0]
    assert (job["play_status"], job["list_name"]) == ("", "Test")


def test_create_job_needs_a_status_or_a_list(client: TestClient) -> None:
    body = {"title": "Hades", "status": None, "list_name": "  "}
    assert client.post("/api/jobs", json=body).status_code == 422
