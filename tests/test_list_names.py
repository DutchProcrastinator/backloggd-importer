"""Caching the names of the account's Backloggd lists. Only names are stored."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend import queue


def test_names_are_due_until_first_read_then_not(db_path: Path) -> None:
    conn = queue.connect(db_path)
    assert queue.lists_due(conn)
    queue.save_list_names(conn, ["Soon", "Abandoned"])
    assert not queue.lists_due(conn)
    names, fetched_at = queue.cached_list_names(conn)
    assert names == ["Soon", "Abandoned"]
    assert fetched_at is not None
    conn.close()


def test_a_failed_read_keeps_old_names_and_waits_a_day(db_path: Path) -> None:
    conn = queue.connect(db_path)
    queue.save_list_names(conn, ["Soon"])
    queue.request_list_refresh(conn)
    assert queue.lists_due(conn)
    queue.save_list_names(conn, None)
    assert not queue.lists_due(conn)
    assert queue.cached_list_names(conn)[0] == ["Soon"]
    conn.close()


def test_a_request_makes_names_due_again(db_path: Path) -> None:
    conn = queue.connect(db_path)
    queue.save_list_names(conn, ["Soon"])
    queue.request_list_refresh(conn)
    assert queue.lists_due(conn)
    conn.close()


def test_a_new_read_replaces_the_old_names(db_path: Path) -> None:
    conn = queue.connect(db_path)
    queue.save_list_names(conn, ["Soon", "Abandoned"])
    queue.save_list_names(conn, ["Wall of Shame"])
    assert queue.cached_list_names(conn)[0] == ["Wall of Shame"]
    conn.close()


def test_api_returns_cached_names_and_accepts_a_refresh_request(
    client: TestClient, db_path: Path
) -> None:
    conn = queue.connect(db_path)
    queue.save_list_names(conn, ["Soon"])
    conn.close()
    body = client.get("/api/lists").json()
    assert body["names"] == ["Soon"]
    assert body["fetched_at"] is not None
    assert client.post("/api/lists/refresh").status_code == 202
