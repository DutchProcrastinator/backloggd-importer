"""Tests for the IGDB lookup. HTTP is mocked with httpx.MockTransport; no live calls."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from backend import igdb


def _mock_http(
    games: list[dict[str, object]], calls: list[httpx.Request]
) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        return httpx.Response(200, json=games)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_pick_match_prefers_exact_name_ignoring_case() -> None:
    results = [
        {"name": "Hades II", "slug": "hades-ii"},
        {"name": "hades", "slug": "hades"},
    ]
    match = igdb.pick_match("Hades", results)
    assert match is not None and match.slug == "hades"


def test_pick_match_falls_back_to_close_fuzzy_match() -> None:
    match = igdb.pick_match("Celeste", [{"name": "Celeste ", "slug": "celeste"}])
    assert match is not None and match.slug == "celeste"


def test_pick_match_expands_gta_and_roman_numerals() -> None:
    results = [{"name": "Grand Theft Auto VI", "slug": "grand-theft-auto-vi"}]
    for title in ["GTA VI", "GTA 6", "Grand Theft Auto 6"]:
        match = igdb.pick_match(title, results)
        assert match is not None and match.slug == "grand-theft-auto-vi", title


def test_pick_match_rejects_unrelated_results() -> None:
    assert igdb.pick_match("Hades", [{"name": "Tetris", "slug": "tetris"}]) is None


def test_backloggd_url_uses_slug() -> None:
    match = igdb.GameMatch(name="Hades", slug="hades--1")
    assert match.backloggd_url == "https://www.backloggd.com/games/hades--1/"


def test_find_game_fetches_token_and_queries_igdb() -> None:
    calls: list[httpx.Request] = []

    async def main() -> igdb.Lookup:
        async with _mock_http([{"name": "Hades", "slug": "hades"}], calls) as http:
            client = igdb.IGDBClient("id", "secret", http)
            first = await client.find_game("Hades")
            await client.find_game("Hades")  # token must be reused
            return first

    match = asyncio.run(main()).match
    assert match is not None and match.slug == "hades"
    token_calls = [c for c in calls if c.url.host == "id.twitch.tv"]
    game_calls = [c for c in calls if c.url.host == "api.igdb.com"]
    assert len(token_calls) == 1 and len(game_calls) == 2
    assert game_calls[0].headers["Authorization"] == "Bearer tok"
    assert game_calls[0].headers["Client-ID"] == "id"
    assert "secret" not in str(token_calls[0].url)
    assert b'search "Hades"' in game_calls[0].content


def test_find_game_returns_none_when_nothing_matches() -> None:
    calls: list[httpx.Request] = []

    async def main() -> igdb.Lookup:
        async with _mock_http([], calls) as http:
            return await igdb.IGDBClient("id", "secret", http).find_game("Nonexistent")

    assert asyncio.run(main()) == igdb.Lookup(None)


@pytest.mark.parametrize(
    "text",
    [
        "https://store.steampowered.com/app/1145360/Hades/",
        "  store.steampowered.com/app/1145360  ",
        "https://store.steampowered.com/app/1145360/Hades/?snr=1_7",
        "https://steamcommunity.com/app/1145360",
        "https://s.team/a/1145360",
        "steam:1145360",
    ],
)
def test_steam_app_id_reads_urls_and_prefix(text: str) -> None:
    assert igdb.steam_app_id(text) == "1145360"


@pytest.mark.parametrize(
    "text", ["1942", "Hades", "https://store.steampowered.com/sub/123/"]
)
def test_steam_app_id_ignores_titles_and_non_game_links(text: str) -> None:
    assert igdb.steam_app_id(text) is None


def test_find_game_resolves_steam_url_through_external_games() -> None:
    calls: list[httpx.Request] = []
    rows: list[dict[str, object]] = [
        {"uid": "1145360", "game": {"name": "Hades", "slug": "hades--1"}}
    ]

    async def main() -> igdb.Lookup:
        async with _mock_http(rows, calls) as http:
            client = igdb.IGDBClient("id", "secret", http)
            return await client.find_game(
                "https://store.steampowered.com/app/1145360/Hades/"
            )

    match = asyncio.run(main()).match
    assert match is not None and match.slug == "hades--1"
    assert calls[-1].url.path == "/v4/external_games"
    assert b'uid = "1145360"' in calls[-1].content


def test_find_game_returns_none_for_unknown_steam_id() -> None:
    calls: list[httpx.Request] = []

    async def main() -> igdb.Lookup:
        async with _mock_http([], calls) as http:
            return await igdb.IGDBClient("id", "secret", http).find_game(
                "steam:999999999"
            )

    assert asyncio.run(main()) == igdb.Lookup(None)


def test_find_game_offers_candidates_when_unsure() -> None:
    rows: list[dict[str, object]] = [
        {"name": "Hades II", "slug": "hades-ii", "first_release_date": 1758758400}
    ]

    async def main() -> igdb.Lookup:
        async with _mock_http(rows, []) as http:
            return await igdb.IGDBClient("id", "secret", http).find_game("Had")

    found = asyncio.run(main())
    assert found.match is None
    assert found.candidates == (
        igdb.GameMatch(name="Hades II", slug="hades-ii", year=2025),
    )


DOOMS: list[dict[str, object]] = [
    {"name": "Doom", "slug": "doom--1", "first_release_date": 1016582400},  # 2002-03
    {"name": "Doom", "slug": "doom", "first_release_date": 738892800},  # 1993-06
    {"name": "Doom", "slug": "doom-2016", "first_release_date": 1463097600},
]


def _find(title: str, rows: list[dict[str, object]]) -> igdb.Lookup:
    async def main() -> igdb.Lookup:
        async with _mock_http(rows, []) as http:
            return await igdb.IGDBClient("id", "secret", http).find_game(title)

    return asyncio.run(main())


def test_split_year_reads_parentheses_and_brackets() -> None:
    assert igdb.split_year("Dune (1992)") == ("Dune", 1992)
    assert igdb.split_year("Dune[1992]") == ("Dune", 1992)
    assert igdb.split_year("Dune II") == ("Dune II", None)
    assert igdb.split_year("Blade Runner (Remastered)") == (
        "Blade Runner (Remastered)",
        None,
    )


def test_find_game_uses_year_to_choose_between_same_names() -> None:
    match = _find("Doom (1993)", DOOMS).match
    assert match is not None and match.slug == "doom"
    match = _find("Doom (2016)", DOOMS).match
    assert match is not None and match.slug == "doom-2016"


def test_find_game_year_allows_one_year_difference() -> None:
    match = _find("Doom (1994)", DOOMS).match
    assert match is not None and match.slug == "doom"


def test_find_game_asks_when_same_name_has_no_year() -> None:
    found = _find("Doom", DOOMS)
    assert found.match is None and len(found.candidates) == 3
    assert found.reason is not None and "year" in found.reason


def test_find_game_wrong_year_offers_candidates() -> None:
    found = _find("Doom (1980)", DOOMS)
    assert found.match is None and len(found.candidates) == 3
