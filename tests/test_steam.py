"""Tests for the Steam import. HTTP is mocked with httpx.MockTransport; no live calls."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import queue
from backend.app import app, get_http, get_igdb, get_steam
from backend.igdb import IGDBClient
from backend.steam import (
    SteamClient,
    SteamError,
    SteamGame,
    count_package_links,
    linked_app_ids,
)

STEAM_ID = "76561197960287930"
KEY = "secret-key"
RESPONSES: dict[str, dict[str, Any]] = {
    "ResolveVanityURL": {"success": 1, "steamid": STEAM_ID},
    "GetOwnedGames": {
        "game_count": 2,
        "games": [
            {"appid": 10, "name": "Unplayed", "playtime_forever": 0},
            {"appid": 20, "name": "Played", "playtime_forever": 90},
        ],
    },
    "GetWishlist": {
        "items": [
            {"appid": 3, "priority": 0},
            {"appid": 2, "priority": 2},
            {"appid": 1, "priority": 1},
        ]
    },
}


def _handler(request: httpx.Request) -> httpx.Response:
    assert request.headers["x-webapi-key"] == KEY
    assert KEY not in str(request.url)
    method = request.url.path.split("/")[2]
    return httpx.Response(200, json={"response": RESPONSES[method]})


def _run[T](
    call: Callable[[SteamClient], Coroutine[Any, Any, T]],
    handler: Callable[[httpx.Request], httpx.Response] = _handler,
) -> T:
    async def main() -> T:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await call(SteamClient(KEY, http))

    return asyncio.run(main())


@pytest.mark.parametrize(
    "profile",
    [
        STEAM_ID,
        f"https://steamcommunity.com/profiles/{STEAM_ID}/",
        "steamcommunity.com/id/me",
        "me",
    ],
)
def test_resolve_steam_id(profile: str) -> None:
    assert _run(lambda s: s.resolve_steam_id(profile)) == STEAM_ID


def test_resolve_steam_id_rejects_other_text() -> None:
    with pytest.raises(SteamError):
        _run(lambda s: s.resolve_steam_id("https://example.com/me"))


def test_owned_games_are_most_played_first() -> None:
    games = _run(lambda s: s.owned_games(STEAM_ID))
    assert games == [SteamGame(20, "Played", 90), SteamGame(10, "Unplayed", 0)]


def test_wishlist_keeps_priority_order_with_unranked_last() -> None:
    assert [g.appid for g in _run(lambda s: s.wishlist(STEAM_ID))] == [1, 2, 3]


def test_hidden_library_and_wishlist_are_explained() -> None:
    def hidden(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": {}})

    with pytest.raises(SteamError, match="hidden"):
        _run(lambda s: s.owned_games(STEAM_ID), hidden)
    with pytest.raises(SteamError, match="empty or hidden"):
        _run(lambda s: s.wishlist(STEAM_ID), hidden)


def test_http_error_does_not_leak_the_url_or_key() -> None:
    def denied(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    with pytest.raises(SteamError) as caught:
        _run(lambda s: s.owned_games(STEAM_ID), denied)
    assert STEAM_ID not in str(caught.value) and KEY not in str(caught.value)


@pytest.fixture
def steam_api(client: TestClient) -> Iterator[TestClient]:
    def mock_http() -> httpx.AsyncClient:
        def handler(request: httpx.Request) -> httpx.Response:
            if "IStoreBrowseService" in request.url.path:
                rows = [{"success": 1, "appid": 2, "name": "Extra Pack", "type": 4}]
                return httpx.Response(200, json={"response": {"store_items": rows}})
            if request.url.host == "api.steampowered.com":
                return _handler(request)
            if request.url.host == "id.twitch.tv":
                return httpx.Response(
                    200, json={"access_token": "t", "expires_in": 3600}
                )
            return httpx.Response(200, json=[{"uid": "1", "game": {"name": "Hades"}}])

        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    http = mock_http()
    app.dependency_overrides[get_http] = lambda: http
    app.dependency_overrides[get_steam] = lambda: SteamClient(KEY, http)
    app.dependency_overrides[get_igdb] = lambda: IGDBClient("id", "s", http)
    yield client


def test_preview_names_wishlist_games_from_igdb_and_queues_nothing(
    steam_api: TestClient,
) -> None:
    response = steam_api.post(
        "/api/steam/preview", json={"profile": "me", "source": "wishlist"}
    )
    assert response.status_code == 200
    assert [g["name"] for g in response.json()["games"]] == [
        "Hades",
        "Extra Pack",
        None,
    ]
    assert steam_api.get("/api/jobs").json() == []


def test_import_queues_by_app_id_and_skips_repeats(client: TestClient) -> None:
    body = {
        "games": [{"appid": 20, "name": "Played"}, {"appid": 10}],
        "status": "Backlog",
    }
    assert client.post("/api/steam/import", json=body).json() == {
        "added": 2,
        "skipped": 0,
    }
    assert client.post("/api/steam/import", json=body).json() == {
        "added": 0,
        "skipped": 2,
    }
    other_status = {**body, "status": "Wishlist"}
    assert client.post("/api/steam/import", json=other_status).json()["added"] == 2
    jobs = client.get("/api/jobs").json()
    assert {(j["title"], j["name"]) for j in jobs} == {
        ("steam:20", "Played"),
        ("steam:10", None),
    }


def test_import_needs_a_status_or_list(client: TestClient) -> None:
    body = {"games": [{"appid": 20}], "status": None}
    assert client.post("/api/steam/import", json=body).status_code == 422


def test_old_jobs_needing_the_user_stay_listed(db_path: Path) -> None:
    conn = queue.connect(db_path)
    first = queue.enqueue(conn, "a")
    queue.enqueue(conn, "b")
    queue.enqueue(conn, "c")
    queue.set_needs_input(conn, first, [], "no IGDB match")
    assert [j["title"] for j in queue.list_jobs(conn, limit=1)] == ["c", "a"]
    conn.close()


PAGE = """
<a href="https://store.steampowered.com/app/1/Hades/">Hades</a>
<a href="http://store.steampowered.com/agecheck/app/2">Mature</a>
<a href="https://steamcommunity.com/app/1">same game again</a>
<img src="https://cdn.cloudflare.steamstatic.com/steam/apps/99/header.jpg">
<a href="https://store.steampowered.com/sub/77/">a package</a> s.team/a/3
"""


def test_links_are_read_from_a_page_in_order_without_repeats() -> None:
    assert linked_app_ids(PAGE) == [1, 2, 3]
    assert count_package_links(PAGE) == 1


def test_links_endpoint_names_games_and_queues_nothing(steam_api: TestClient) -> None:
    body = steam_api.post("/api/steam/links", json={"text": PAGE}).json()
    assert [(g["appid"], g["name"]) for g in body["games"]] == [
        (1, "Hades"),
        (2, "Extra Pack"),
        (3, None),
    ]
    assert [(g["known"], g["dlc"]) for g in body["games"]] == [
        (True, False),
        (False, True),
        (False, False),
    ]
    assert body["packages"] == 1
    assert steam_api.get("/api/jobs").json() == []


def test_banned_apps_are_hidden_and_not_queued_until_unbanned(
    steam_api: TestClient,
) -> None:
    assert (
        steam_api.post(
            "/api/banned", json={"appid": 2, "name": "Extra Pack"}
        ).status_code
        == 201
    )
    links = steam_api.post("/api/steam/links", json={"text": PAGE}).json()
    assert ([g["appid"] for g in links["games"]], links["banned"]) == ([1, 3], 1)
    preview = steam_api.post(
        "/api/steam/preview", json={"profile": "me", "source": "wishlist"}
    )
    assert [g["appid"] for g in preview.json()["games"]] == [1, 3]
    body = {"games": [{"appid": 1}, {"appid": 2}]}
    assert steam_api.post("/api/steam/import", json=body).json()["added"] == 1
    assert steam_api.get("/api/banned").json() == [{"appid": 2, "name": "Extra Pack"}]
    assert steam_api.delete("/api/banned/2").status_code == 200
    assert steam_api.delete("/api/banned/2").status_code == 404
    assert steam_api.post("/api/steam/import", json=body).json()["added"] == 1
