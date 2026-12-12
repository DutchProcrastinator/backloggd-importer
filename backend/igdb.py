"""IGDB lookup: game title -> IGDB slug -> Backloggd URL. Async HTTP via httpx.

Credentials come from IGDB_CLIENT_ID / IGDB_CLIENT_SECRET (Twitch OAuth client credentials).
"""

from __future__ import annotations

import difflib
import time
from dataclasses import dataclass

import httpx

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
GAMES_URL = "https://api.igdb.com/v4/games"
BACKLOGGD_GAME_URL = "https://www.backloggd.com/games/{slug}/"
FUZZY_THRESHOLD = 0.85


@dataclass(frozen=True)
class GameMatch:
    name: str
    slug: str

    @property
    def backloggd_url(self) -> str:
        return BACKLOGGD_GAME_URL.format(slug=self.slug)


ROMAN_NUMERALS = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9", "x": "10"}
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


def pick_match(title: str, results: list[dict[str, str]]) -> GameMatch | None:
    """Pick the IGDB result whose name matches `title`: exact first, then fuzzy."""
    candidates = [r for r in results if r.get("name") and r.get("slug")]
    target = _normalize(title)
    for r in candidates:
        if _normalize(r["name"]) == target:
            return GameMatch(name=r["name"], slug=r["slug"])
    best: tuple[float, dict[str, str]] | None = None
    for r in candidates:
        score = difflib.SequenceMatcher(None, target, _normalize(r["name"])).ratio()
        if score >= FUZZY_THRESHOLD and (best is None or score > best[0]):
            best = (score, r)
    if best is None:
        return None
    return GameMatch(name=best[1]["name"], slug=best[1]["slug"])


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
                params={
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

    async def find_game(self, title: str) -> GameMatch | None:
        """Search IGDB for `title` and return the best match, or None."""
        token = await self._access_token()
        query = f'search "{title.replace(chr(34), "")}"; fields name,slug; limit 5;'
        resp = await self._http.post(
            GAMES_URL,
            headers={"Client-ID": self._client_id, "Authorization": f"Bearer {token}"},
            content=query.encode(),
        )
        resp.raise_for_status()
        results: list[dict[str, str]] = resp.json()
        return pick_match(title, results)
