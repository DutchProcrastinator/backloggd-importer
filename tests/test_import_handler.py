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
from backend.steam import StoreItem


class FakeIGDB:
    def __init__(self, found: Lookup) -> None:
        self._found = found

    async def find_game(self, title: str) -> Lookup:
        return self._found


class FakeBrowser:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.blocked_by = ""

    async def set_status(
        self, url: str, status: str, unless: tuple[str, ...] = ()
    ) -> bool | str:
        self.calls.append((url, status))
        return self.blocked_by if self.blocked_by in unless else True

    async def add_to_list(self, url: str, list_name: str) -> bool:
        self.calls.append((url, f"list:{list_name}"))
        return True


def _process(
    db_path: Path, found: Lookup, browser: FakeBrowser
) -> list[dict[str, Any]]:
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
    ("play_status", "expected"),
    [("Backlog", ["Backlog", "list:Test"]), ("", ["list:Test"])],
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


@pytest.mark.parametrize(
    ("only_new", "note"), [(True, "already Played"), (False, None)]
)
def test_only_new_leaves_a_played_game_alone_but_still_lists_it(
    db_path: Path, only_new: bool, note: str | None
) -> None:
    conn = queue.connect(db_path)
    queue.enqueue_games(conn, [("steam:1", None)], "Backlog", "Test", only_new=only_new)
    browser = FakeBrowser()
    browser.blocked_by = "Played"
    found = Lookup(GameMatch(name="Hades", slug="hades--1"))
    steps = worker.make_import_handlers(FakeIGDB(found), browser)  # type: ignore[arg-type]
    asyncio.run(worker.process_next(conn, *steps))
    job = queue.list_jobs(conn)[0]
    conn.close()
    assert job["status"] == "done"
    assert job["error"] == (f"{note}, not added to Backlog" if note else None)
    assert [action for _, action in browser.calls] == ["Backlog", "list:Test"]


def test_unsure_match_waits_for_input_with_candidates(db_path: Path) -> None:
    browser = FakeBrowser()
    found = Lookup(None, (GameMatch(name="Hades II", slug="hades-ii", year=2025),))
    jobs = _process(db_path, found, browser)
    assert browser.calls == []
    assert jobs[0]["status"] == "needs_input"
    assert jobs[0]["candidates"] == [
        {"name": "Hades II", "slug": "hades-ii", "year": 2025, "platforms": []}
    ]


def test_no_results_waits_for_a_corrected_title(db_path: Path) -> None:
    jobs = _process(db_path, Lookup(None), FakeBrowser())
    assert (jobs[0]["status"], jobs[0]["error"]) == ("needs_input", "no IGDB match")


def test_unlinked_steam_dlc_gets_its_name_a_warning_and_suggestions(
    db_path: Path,
) -> None:
    class Unlinked(FakeIGDB):
        async def suggest(self, titles: list[str]) -> tuple[GameMatch, ...]:
            assert titles == ["Hades - Extra Pack", "Hades"]
            return (GameMatch(name="Hades", slug="hades--1"),)

    async def store(app_ids: list[int]) -> dict[int, StoreItem]:
        items = {5: StoreItem("Hades - Extra Pack", True, 1), 1: StoreItem("Hades")}
        return {i: items[i] for i in app_ids if i in items}

    conn = queue.connect(db_path)
    queue.enqueue(conn, "steam:5")
    steps = worker.make_import_handlers(Unlinked(Lookup(None)), FakeBrowser(), store)  # type: ignore[arg-type]
    asyncio.run(worker.process_next(conn, *steps))
    job = queue.list_jobs(conn)[0]
    conn.close()
    assert (job["status"], job["name"]) == ("needs_input", "Hades - Extra Pack")
    assert job["error"] == "Probably unwanted: Steam lists this as DLC for Hades"
    assert [c["slug"] for c in job["candidates"]] == ["hades--1"]


def test_load_env_sets_missing_keys_without_overriding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text(
        '# comment\nIGDB_CLIENT_ID="abc"\nIGDB_CLIENT_SECRET=xyz\n\nBROKEN_LINE\n'
    )
    monkeypatch.setenv("IGDB_CLIENT_SECRET", "keep-me")
    monkeypatch.delenv("IGDB_CLIENT_ID", raising=False)
    load_env(env)
    assert os.environ["IGDB_CLIENT_ID"] == "abc"
    assert os.environ["IGDB_CLIENT_SECRET"] == "keep-me"
