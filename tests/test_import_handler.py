"""Tests for the real job handler and .env loader, using fake IGDB and browser objects."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

import pytest

from backend import queue, worker
from backend.config import load_env
from backend.igdb import GameMatch, Lookup


class FakeIGDB:
    def __init__(self, found: Lookup) -> None:
        self._found = found

    async def find_game(self, title: str) -> Lookup:
        return self._found


class FakeBrowser:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def set_status(self, url: str, status: str) -> bool:
        self.calls.append((url, status))
        return True

    async def add_to_list(self, url: str, list_name: str) -> bool:
        self.calls.append((url, f"list:{list_name}"))
        return True


def _process(db_path: Path, found: Lookup, browser: FakeBrowser) -> list[dict[str, Any]]:
    conn = queue.connect(db_path)
    queue.enqueue(conn, "Hades", "Wishlist")
    steps = worker.make_import_handlers(FakeIGDB(found), browser)  # type: ignore[arg-type]
    asyncio.run(worker.process_next(conn, *steps))
    jobs = queue.list_jobs(conn)
    conn.close()
    return jobs


def test_match_sets_status_on_the_game_page(db_path: Path) -> None:
    browser = FakeBrowser()
    jobs = _process(db_path, Lookup(GameMatch(name="Hades", slug="hades--1")), browser)
    assert browser.calls == [("https://www.backloggd.com/games/hades--1/", "Wishlist")]
    assert jobs[0]["status"] == "done"


@pytest.mark.parametrize(
    ("play_status", "expected"), [("Backlog", ["Backlog", "list:Test"]), ("", ["list:Test"])]
)
def test_list_is_added_with_or_without_a_status(
    db_path: Path, play_status: str, expected: list[str]
) -> None:
    conn = queue.connect(db_path)
    queue.enqueue(conn, "Hades", play_status, "Test")
    browser = FakeBrowser()
    found = Lookup(GameMatch(name="Hades", slug="hades--1"))
    steps = worker.make_import_handlers(FakeIGDB(found), browser)  # type: ignore[arg-type]
    asyncio.run(worker.process_next(conn, *steps))
    conn.close()
    assert [action for _, action in browser.calls] == expected


def test_unsure_match_waits_for_input_with_candidates(db_path: Path) -> None:
    browser = FakeBrowser()
    found = Lookup(None, (GameMatch(name="Hades II", slug="hades-ii", year=2025),))
    jobs = _process(db_path, found, browser)
    assert browser.calls == []
    assert jobs[0]["status"] == "needs_input"
    assert jobs[0]["candidates"] == [{"name": "Hades II", "slug": "hades-ii", "year": 2025}]


def test_no_results_waits_for_a_corrected_title(db_path: Path) -> None:
    jobs = _process(db_path, Lookup(None), FakeBrowser())
    assert (jobs[0]["status"], jobs[0]["error"]) == ("needs_input", "no IGDB match")


def test_load_env_sets_missing_keys_without_overriding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / ".env"
    env.write_text('# comment\nIGDB_CLIENT_ID="abc"\nIGDB_CLIENT_SECRET=xyz\n\nBROKEN_LINE\n')
    monkeypatch.setenv("IGDB_CLIENT_SECRET", "keep-me")
    monkeypatch.delenv("IGDB_CLIENT_ID", raising=False)
    load_env(env)
    assert os.environ["IGDB_CLIENT_ID"] == "abc"
    assert os.environ["IGDB_CLIENT_SECRET"] == "keep-me"
