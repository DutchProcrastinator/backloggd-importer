"""Tests for the real job handler and .env loader, using fake IGDB and browser objects."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest

from backend import queue, worker
from backend.igdb import GameMatch


class FakeIGDB:
    def __init__(self, match: GameMatch | None) -> None:
        self._match = match

    async def find_game(self, title: str) -> GameMatch | None:
        return self._match


class FakeBrowser:
    def __init__(self) -> None:
        self.urls: list[str] = []

    async def set_played(self, url: str) -> str:
        self.urls.append(url)
        return "Played"


def test_handler_sets_played_on_resolved_url() -> None:
    browser = FakeBrowser()
    match = GameMatch(name="Hades", slug="hades--1")
    handle = worker.make_import_handler(FakeIGDB(match), browser)  # type: ignore[arg-type]
    asyncio.run(handle("Hades"))
    assert browser.urls == ["https://www.backloggd.com/games/hades--1/"]


def test_handler_raises_when_no_igdb_match() -> None:
    browser = FakeBrowser()
    handle = worker.make_import_handler(FakeIGDB(None), browser)  # type: ignore[arg-type]
    with pytest.raises(LookupError):
        asyncio.run(handle("Nonexistent"))
    assert browser.urls == []


def test_unmatched_job_is_marked_failed(db_path: Path) -> None:
    conn = queue.connect(db_path)
    queue.enqueue(conn, "Nonexistent")
    handle = worker.make_import_handler(FakeIGDB(None), FakeBrowser())  # type: ignore[arg-type]
    asyncio.run(worker.process_next(conn, handle))
    assert queue.count_by_status(conn) == {"failed": 1}
    conn.close()


def test_load_env_sets_missing_keys_without_overriding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / ".env"
    env.write_text('# comment\nIGDB_CLIENT_ID="abc"\nIGDB_CLIENT_SECRET=xyz\n\nBROKEN_LINE\n')
    monkeypatch.setenv("IGDB_CLIENT_SECRET", "keep-me")
    monkeypatch.delenv("IGDB_CLIENT_ID", raising=False)
    worker.load_env(env)
    assert os.environ["IGDB_CLIENT_ID"] == "abc"
    assert os.environ["IGDB_CLIENT_SECRET"] == "keep-me"
