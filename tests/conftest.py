"""Shared fixtures. Every test uses a temporary SQLite file, never the real queue."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import queue
from backend.app import app, get_conn


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "test.sqlite3"


@pytest.fixture
def client(db_path: Path) -> Iterator[TestClient]:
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
