"""IGDB lookup: game title or Steam URL -> IGDB slug -> Backloggd URL. Async HTTP via httpx.

Credentials come from IGDB_CLIENT_ID / IGDB_CLIENT_SECRET (Twitch OAuth client credentials).
"""

from __future__ import annotations

import difflib
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from backend.platforms import best_platform

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
GAMES_URL = "https://api.igdb.com/v4/games"
BACKLOGGD_GAME_URL = "https://www.backloggd.com/games/{slug}/"
FUZZY_THRESHOLD = 0.85
EXTERNAL_GAMES_URL = "https://api.igdb.com/v4/external_games"
STEAM_SOURCE_ID = 1  # IGDB's external_game_source id for Steam
# An app ID can have several IGDB rows, so a batch stays well under the 500-row reply limit.
BATCH_SIZE = 200
# A bare number is not accepted as an app ID: some games are named with one ("1942").
STEAM_REFERENCE = re.compile(
    r"(?:steam:|(?:https?://)?(?:(?:store\.steampowered|steamcommunity)\.com/app|s\.team/a)/)"
    r"(\d+)(?:[/?#]\S*)?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GameMatch:
    name: str
    slug: str
    year: int | None = None
    platforms: tuple[str, ...] = ()

    @property
    def best_platform(self) -> str | None:
        """The platform to log this game on, by the user's ranking."""
        return best_platform(self.platforms)

    @property
    def backloggd_url(self) -> str:
        return BACKLOGGD_GAME_URL.format(slug=self.slug)


ROMAN_NUMERALS = {
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "v": "5",
    "vi": "6",
    "vii": "7",
    "viii": "8",
    "ix": "9",
    "x": "10",
}
ALIASES = {"gta": "grand theft auto"}


def _normalize(text: str) -> str:
    """Lowercase, expand common aliases (GTA) and map Roman numerals to digits."""
    words: list[str] = []
    for word in text.lower().replace(":", " ").split():
        if word in ALIASES:
            words.extend(ALIASES[word].split())
        else:
            words.append(ROMAN_NUMERALS.get(word, word))
    return " ".join(words)


YEAR_SUFFIX = re.compile(r"^(?P<title>.*\S)\s*[(\[](?P<year>(?:19|20)\d{2})[)\]]$")


def split_year(text: str) -> tuple[str, int | None]:
    """Split "Dune (1992)" into ("Dune", 1992); a title without a trailing year is unchanged."""
    found = YEAR_SUFFIX.match(text.strip())
    if found is None:
        return text.strip(), None
    return found.group("title"), int(found.group("year"))


def steam_app_id(text: str) -> str | None:
    """Return the app ID if `text` is a Steam game URL or `steam:<id>`, else None."""
    found = STEAM_REFERENCE.fullmatch(text.strip())
    return found.group(1) if found else None


@dataclass(frozen=True)
class Lookup:
    """A confident match, or else the games the user can choose from."""

    match: GameMatch | None
    candidates: tuple[GameMatch, ...] = ()
    # Set when there is no match: what to call the job, and why the user is asked.
    name: str | None = None
    reason: str | None = None


def _game(row: dict[str, Any]) -> GameMatch:
    released = row.get("first_release_date")
    year = None if released is None else datetime.fromtimestamp(released, UTC).year
    platforms = tuple(p["name"] for p in row.get("platforms", []) if p.get("name"))
    return GameMatch(name=row["name"], slug=row["slug"], year=year, platforms=platforms)


def pick_match(title: str, results: list[dict[str, Any]]) -> GameMatch | None:
    """Pick the IGDB result whose name matches `title`: exact first, then fuzzy."""
    candidates = [r for r in results if r.get("name") and r.get("slug")]
    target = _normalize(title)
    for r in candidates:
        if _normalize(r["name"]) == target:
            return _game(r)
    best: tuple[float, dict[str, Any]] | None = None
    for r in candidates:
        score = difflib.SequenceMatcher(None, target, _normalize(r["name"])).ratio()
        if score >= FUZZY_THRESHOLD and (best is None or score > best[0]):
            best = (score, r)
    if best is None:
        return None
    return _game(best[1])


class IGDBClient:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        http: httpx.AsyncClient,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._http = http
        self._token: str | None = None
        self._token_expires_at = 0.0

    async def _access_token(self) -> str:
        if self._token is None or time.monotonic() >= self._token_expires_at:
            resp = await self._http.post(
                TOKEN_URL,
                data={  # request body, not the query string: URLs end up in logs
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "grant_type": "client_credentials",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            self._token = str(data["access_token"])
            # Refresh a minute early so a request never goes out with an expired token.
            self._token_expires_at = time.monotonic() + float(data["expires_in"]) - 60
        return self._token

    async def _query(self, url: str, query: str) -> list[dict[str, Any]]:
        token = await self._access_token()
        resp = await self._http.post(
            url,
            headers={"Client-ID": self._client_id, "Authorization": f"Bearer {token}"},
            content=query.encode(),
        )
        resp.raise_for_status()
        results: list[dict[str, Any]] = resp.json()
        return results

    async def find_game(self, title: str) -> Lookup:
        """Resolve a title or Steam reference to a game, with candidates if unsure."""
        app_id = steam_app_id(title)
        if app_id is not None:
            return Lookup(await self.find_by_steam_id(app_id))
        title, year = split_year(title)
        results = [
            r for r in await self._search(title) if r.get("name") and r.get("slug")
        ]
        everything = tuple(_game(r) for r in results)
        if year is not None:
            # IGDB and Backloggd can disagree on the year by one (regional releases).
            for tolerance in (0, 1):
                near = [
                    r
                    for r, g in zip(results, everything, strict=True)
                    if g.year is not None and abs(g.year - year) <= tolerance
                ]
                match = pick_match(title, near)
                if match is not None:
                    return Lookup(match)
            return Lookup(
                None,
                everything,
                reason=f"no match for {title} from {year}; pick a game",
            )
        same = {
            g.slug: g
            for r, g in zip(results, everything, strict=True)
            if _normalize(r["name"]) == _normalize(title)
        }
        if len(same) > 1:
            return Lookup(
                None,
                tuple(same.values()),
                reason=f"several games are named {title}; pick one (or add a year: {title} (1993))",
            )
        match = pick_match(title, results)
        return Lookup(match) if match is not None else Lookup(None, everything)

    async def _search(self, title: str) -> list[dict[str, Any]]:
        query = f'search "{title.replace(chr(34), "")}"; fields name,slug,first_release_date,platforms.name; limit 10;'
        return await self._query(GAMES_URL, query)

    async def suggest(self, titles: list[str], limit: int = 8) -> tuple[GameMatch, ...]:
        """Games that might be meant by any of `titles`, best guesses first.

        A name with a subtitle ("Game - Extra Pack") is also searched without it.
        """
        queries: list[str] = []
        for title in titles:
            clean = re.sub(r"[™®©]", "", title).strip()
            queries += [clean, re.split(r":| [-–—] ", clean)[0].strip()]
        found: dict[str, GameMatch] = {}
        for query in dict.fromkeys(q for q in queries if q):
            for row in await self._search(query):
                if row.get("name") and row.get("slug"):
                    found.setdefault(row["slug"], _game(row))
        return tuple(found.values())[:limit]

    async def find_by_steam_id(self, app_id: str) -> GameMatch | None:
        """Look up the game IGDB links to a Steam app ID."""
        query = (
            "fields game.name,game.slug; "
            f'where external_game_source = {STEAM_SOURCE_ID} & uid = "{int(app_id)}"; limit 5;'
        )
        for row in await self._query(EXTERNAL_GAMES_URL, query):
            game = row.get("game") or {}
            if game.get("name") and game.get("slug"):
                return GameMatch(name=game["name"], slug=game["slug"])
        return None

    async def steam_id_for(self, slug: str) -> int | None:
        """The Steam app IGDB links to a game, if any."""
        query = (
            "fields uid; "
            f'where external_game_source = {STEAM_SOURCE_ID} & game.slug = "{slug.replace(chr(34), "")}";'
            " limit 10;"
        )
        rows = await self._query(EXTERNAL_GAMES_URL, query)
        ids = [int(r["uid"]) for r in rows if str(r.get("uid", "")).isdigit()]
        return min(ids, default=None)

    async def names_by_steam_ids(self, app_ids: list[int]) -> dict[int, str]:
        """Game names for many Steam app IDs at once; unknown IDs are left out."""
        names: dict[int, str] = {}
        for start in range(0, len(app_ids), BATCH_SIZE):
            uids = ",".join(f'"{int(i)}"' for i in app_ids[start : start + BATCH_SIZE])
            query = (
                "fields uid,game.name; "
                f"where external_game_source = {STEAM_SOURCE_ID} & uid = ({uids}); limit 500;"
            )
            for row in await self._query(EXTERNAL_GAMES_URL, query):
                name = (row.get("game") or {}).get("name")
                if name:
                    names[int(row["uid"])] = name
        return names
