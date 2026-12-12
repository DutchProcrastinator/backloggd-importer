"""Low-rating warnings, the "already there" outcome and the import summary."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import queue, worker
from backend.igdb import GameMatch, Lookup
from backend.steam import StoreItem


class FakeBrowser:
    def __init__(self, rating: float | None = None, active: tuple[str, ...] = ()) -> None:
        self.rating, self.active = rating, active

    async def inspect(self, url: str) -> tuple[float | None, tuple[str, ...]]:
        return self.rating, self.active

    async def set_status(self, url: str, status: str, unless: tuple[str, ...] = ()) -> bool:
        return status not in self.active

    async def add_to_list(self, url: str, list_name: str) -> bool:
        return False


class FakeIGDB:
    async def find_game(self, title: str) -> Lookup:
        return Lookup(GameMatch(name=title, slug="game"))

    async def steam_id_for(self, slug: str) -> int:
        return 7


async def _store(app_ids: list[int]) -> dict[int, StoreItem]:
    return {7: StoreItem("Game", review_score=4, review_label="Mostly Negative")}


def _drain(db_path: Path, browser: FakeBrowser) -> None:
    async def main() -> None:
        conn = queue.connect(db_path)
        steps = worker.make_import_handlers(FakeIGDB(), browser)  # type: ignore[arg-type]
        check = worker.make_rating_check(conn, FakeIGDB(), browser, _store)  # type: ignore[arg-type]
        while await worker.process_next(conn, *steps, check=check) is not worker.Outcome.IDLE:
            pass
        conn.close()

    asyncio.run(main())


@pytest.mark.parametrize(
    ("rating", "settings", "warning"),
    [
        (1.0, {}, "Check before adding: Steam reviews are Mostly Negative"),
        (
            1.9,
            {"min_backloggd_rating": 2.0},
            (
                "Check before adding: Backloggd rating 1.9 (your minimum is 2);"
                " Steam reviews are Mostly Negative"
            ),
        ),
        (2.0, {"min_backloggd_rating": 2.0, "max_steam_score": 3}, None),
        (1.0, {"max_steam_score": 0}, None),
    ],
)
def test_low_rated_games_are_held_until_approved(
    client: TestClient,
    db_path: Path,
    rating: float | None,
    settings: dict[str, float],
    warning: str | None,
) -> None:
    conn = queue.connect(db_path)
    queue.save_settings(conn, settings)
    conn.close()
    client.post("/api/jobs", json={"title": "Game", "status": "Backlog"})
    _drain(db_path, FakeBrowser(rating))
    job = client.get("/api/jobs").json()[0]
    assert (job["held"], job["error"]) == (warning is not None, warning)
    if warning:
        assert client.post(f"/api/jobs/{job['id']}/approve").status_code == 200
        _drain(db_path, FakeBrowser(rating))
        assert client.get("/api/jobs").json()[0]["status"] == "done"
    assert client.post(f"/api/jobs/{job['id']}/approve").status_code == 409


def test_early_access_is_warned_about_unless_switched_off(
    client: TestClient, db_path: Path
) -> None:
    async def early(app_ids: list[int]) -> dict[int, StoreItem]:
        return {7: StoreItem("Game", early_access=True)}

    async def check(browser: FakeBrowser) -> str | None:
        conn = queue.connect(db_path)
        run = worker.make_rating_check(conn, FakeIGDB(), browser, early)  # type: ignore[arg-type]
        warning = await run("game", "Game", "Backlog", False)
        conn.close()
        return warning

    assert asyncio.run(check(FakeBrowser())) == "Check before adding: in Early Access"
    assert asyncio.run(check(FakeBrowser(active=("Backlog",)))) is None
    conn = queue.connect(db_path)
    queue.save_settings(conn, {"warn_early_access": 0})
    conn.close()
    # With nothing to warn about and no rating check, Backloggd is not even loaded.
    assert asyncio.run(check(None)) is None  # type: ignore[arg-type]


def test_game_already_there_counts_as_done_but_not_as_new(
    client: TestClient, db_path: Path
) -> None:
    for title, status in (("Old", "Backlog"), ("New", "Wishlist")):
        client.post("/api/jobs", json={"title": title, "status": status, "batch": "b"})
    _drain(db_path, FakeBrowser(active=("Backlog",)))
    jobs = {j["title"]: j for j in client.get("/api/jobs").json()}
    assert (jobs["Old"]["status"], jobs["Old"]["error"]) == ("done", "already in your Backlog")
    assert jobs["New"]["status"] == "needs_input"  # low rated, so not added yet
    assert client.get("/api/summary").json() == {
        "total": 2, "added": 0, "already": 1, "waiting": 0, "attention": 1,
    }


def test_settings_default_and_can_be_changed(client: TestClient) -> None:
    assert client.get("/api/settings").json() == {
        "max_steam_score": 4, "warn_early_access": 1, "min_backloggd_rating": 0,
    }
    changed = {"max_steam_score": 3, "warn_early_access": 0, "min_backloggd_rating": 3.5}
    assert client.put("/api/settings", json=changed).json() == changed
    assert client.put("/api/settings", json={**changed, "min_backloggd_rating": 9}).status_code == 422
