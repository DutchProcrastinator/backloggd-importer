# SPDX-License-Identifier: GPL-3.0-or-later
"""Browser module tests against a fake game page served by Playwright routing (no live site)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from playwright.async_api import Route

from backend.backloggd import (
    BackloggdBrowser,
    BackloggdOfflineError,
    BackloggdSessionError,
)

URL = "https://www.backloggd.com/games/hades--1/"


def _page(active: str) -> str:
    buttons = "".join(
        f'<div class="{name}-btn-container {"btn-play-fill" if name == active else ""}">'
        f'<button class="btn-play" onclick="fetch(\'/log/\', {{method: \'POST\', body: \'{name}\'}})">'
        f'<p class="log-status-btn-label">{name}</p></button></div>'
        for name in ("played", "playing", "backlog", "wishlist")
    )
    # The empty consent element keeps the overlay dismissal from waiting for its timeout.
    return f'<html><body><div class="fc-consent-root"></div>{buttons}</body></html>'


def _run(
    tmp_path: Path, status: str, *, active: str = "", confirm: bool = True, down: str = ""
) -> tuple[bool, list[str]]:
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"cookies": [], "origins": []}))
    posts: list[str] = []

    async def serve(route: Route) -> None:
        if down == "unreachable":
            await route.abort()
        elif down == "server-error":
            await route.fulfill(status=503, body="maintenance")
        elif route.request.method == "POST":
            posts.append(route.request.post_data or "")
            await route.fulfill(json={"action": confirm})
        else:
            await route.fulfill(content_type="text/html", body=_page(active))

    async def main() -> bool:
        async with BackloggdBrowser(state_file=state) as browser:
            assert browser._context is not None
            await browser._context.route("**/*", serve)
            return await browser.set_status(URL, status)

    return asyncio.run(main()), posts


def test_clicks_the_button_for_the_requested_status(tmp_path: Path) -> None:
    changed, posts = _run(tmp_path, "Backlog")
    assert changed is True
    assert posts == ["backlog"]


def test_active_status_is_not_clicked_again(tmp_path: Path) -> None:
    changed, posts = _run(tmp_path, "Wishlist", active="wishlist")
    assert changed is False
    assert posts == []


def test_unconfirmed_click_raises(tmp_path: Path) -> None:
    with pytest.raises(BackloggdSessionError):
        _run(tmp_path, "Played", confirm=False)


def test_unknown_status_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        _run(tmp_path, "Beaten")


@pytest.mark.parametrize("down", ["unreachable", "server-error"])
def test_outage_is_reported_as_offline(tmp_path: Path, down: str) -> None:
    with pytest.raises(BackloggdOfflineError):
        _run(tmp_path, "Played", down=down)
