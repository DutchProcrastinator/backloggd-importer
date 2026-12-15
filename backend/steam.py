"""Steam Web API: a user's owned games and wishlist. Async HTTP via httpx.

The API key is sent in the `x-webapi-key` header, never in the URL: URLs end up in logs
and in httpx error messages.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

API = "https://api.steampowered.com"
STEAM_ID = re.compile(r"7656119\d{10}")
PROFILE_URL = re.compile(
    r"(?:https?://)?steamcommunity\.com/(profiles|id)/([^/?#\s]+)/?(?:[?#]\S*)?",
    re.IGNORECASE,
)
VANITY_NAME = re.compile(r"[A-Za-z0-9_-]{2,32}")
APP_LINK = re.compile(
    r"(?:(?:store\.steampowered|steamcommunity)\.com/(?:agecheck/)?app|s\.team/a)/(\d+)",
    re.IGNORECASE,
)
STORE_BATCH = 100
DLC_TYPE = 4  # IStoreBrowseService's item type for downloadable content
PACKAGE_LINK = re.compile(
    r"store\.steampowered\.com/(?:sub|bundle)/(\d+)", re.IGNORECASE
)


class SteamError(Exception):
    """A problem the user can act on. The message is safe to show and to log."""


@dataclass(frozen=True)
class SteamGame:
    appid: int
    name: str | None = None
    playtime_minutes: int | None = None


@dataclass(frozen=True)
class StoreItem:
    name: str
    is_dlc: bool = False
    parent_appid: int | None = None
    # Steam's review summary: 1 (Overwhelmingly Negative) to 9 (Overwhelmingly Positive).
    review_score: int | None = None
    review_label: str | None = None
    early_access: bool = False


def low_review(item: StoreItem | None, threshold: int) -> str | None:
    """The review label if it is `threshold` or worse, else None. A threshold of 0 is off."""
    if item is None or not item.review_score or item.review_score > threshold:
        return None
    return item.review_label


async def store_items(
    http: httpx.AsyncClient, app_ids: list[int]
) -> dict[int, StoreItem]:
    """What the Steam store calls each app. Needs no API key.

    This only adds detail, so apps the store does not know, or a failed request,
    are left out rather than raised.
    """
    items: dict[int, StoreItem] = {}
    for start in range(0, len(app_ids), STORE_BATCH):
        request = {
            "ids": [{"appid": i} for i in app_ids[start : start + STORE_BATCH]],
            "context": {"language": "english", "country_code": "US"},
            "data_request": {"include_reviews": True, "include_release": True},
        }
        try:
            resp = await http.get(
                f"{API}/IStoreBrowseService/GetItems/v1/",
                params={"input_json": json.dumps(request)},
            )
            resp.raise_for_status()
            rows = resp.json()["response"].get("store_items", [])
        except (httpx.HTTPError, ValueError, KeyError):
            break
        for row in rows:
            if row.get("success") == 1 and row.get("name") and row.get("appid"):
                reviews = (row.get("reviews") or {}).get("summary_filtered") or {}
                if not reviews.get("review_count"):
                    reviews = {}
                items[int(row["appid"])] = StoreItem(
                    name=row["name"],
                    is_dlc=row.get("type") == DLC_TYPE,
                    parent_appid=(row.get("related_items") or {}).get("parent_appid"),
                    review_score=reviews.get("review_score"),
                    review_label=reviews.get("review_score_label"),
                    early_access=bool(row.get("is_early_access")),
                )
    return items


def linked_app_ids(text: str) -> list[int]:
    """App IDs of every Steam game link in a page's HTML or text, in order, without repeats."""
    return list(dict.fromkeys(int(i) for i in APP_LINK.findall(text) if int(i)))


def count_package_links(text: str) -> int:
    """Links to Steam packages and bundles, which name no single game."""
    return len(set(PACKAGE_LINK.findall(text)))


class SteamClient:
    def __init__(self, api_key: str, http: httpx.AsyncClient) -> None:
        self._api_key = api_key
        self._http = http

    async def _get(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        try:
            resp = await self._http.get(
                f"{API}/{path}", params=params, headers={"x-webapi-key": self._api_key}
            )
            resp.raise_for_status()
            body: dict[str, Any] = resp.json()["response"]
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            if code in (401, 403):
                raise SteamError(
                    "Steam rejected the API key (check STEAM_API_KEY)"
                ) from None
            raise SteamError(f"Steam returned an error ({code})") from None
        except (httpx.HTTPError, ValueError, KeyError):
            raise SteamError("Steam could not be reached") from None
        return body

    async def resolve_steam_id(self, profile: str) -> str:
        """Accept a SteamID64, a profile URL or a custom URL name."""
        text = profile.strip()
        url = PROFILE_URL.fullmatch(text)
        if url:
            text = url.group(2)
        if STEAM_ID.fullmatch(text):
            return text
        if not VANITY_NAME.fullmatch(text):
            raise SteamError("enter a SteamID, profile URL or custom profile name")
        body = await self._get("ISteamUser/ResolveVanityURL/v1/", {"vanityurl": text})
        if body.get("success") != 1:
            raise SteamError("no Steam profile with that name")
        return str(body["steamid"])

    async def owned_games(self, steam_id: str) -> list[SteamGame]:
        """The library, most played first."""
        body = await self._get(
            "IPlayerService/GetOwnedGames/v1/",
            {
                "steamid": steam_id,
                "include_appinfo": "1",
                "include_played_free_games": "1",
            },
        )
        if "games" not in body and body.get("game_count") != 0:
            raise SteamError(
                "library is hidden: set Steam's 'Game details' privacy to Public"
            )
        games = [
            SteamGame(int(g["appid"]), g.get("name"), int(g.get("playtime_forever", 0)))
            for g in body.get("games", [])
        ]
        return sorted(
            games, key=lambda g: (-(g.playtime_minutes or 0), (g.name or "").lower())
        )

    async def wishlist(self, steam_id: str) -> list[SteamGame]:
        """Wishlisted apps in the user's priority order. Steam sends no names here."""
        body = await self._get(
            "IWishlistService/GetWishlist/v1/", {"steamid": steam_id}
        )
        items = body.get("items", [])
        if not items:
            raise SteamError(
                "wishlist is empty or hidden by the profile's privacy settings"
            )
        # Priority 0 means "not ranked", so those go last.
        items = sorted(
            items, key=lambda i: (not i.get("priority"), i.get("priority", 0))
        )
        return [SteamGame(int(i["appid"])) for i in items]
