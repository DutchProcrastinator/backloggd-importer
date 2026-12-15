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
        f"<button class=\"btn-play\" onclick=\"fetch('/log/', {{method: 'POST', body: '{name}'}})\">"
        f'<p class="log-status-btn-label">{name}</p></button></div>'
        for name in ("played", "playing", "backlog", "wishlist")
    )
    # The empty consent element keeps the overlay dismissal from waiting for its timeout.
    return f'<html><body><div class="fc-consent-root"></div>{buttons}</body></html>'


def _run(
    tmp_path: Path,
    status: str,
    *,
    active: str = "",
    confirm: bool = True,
    down: str = "",
    unless: tuple[str, ...] = (),
) -> tuple[bool | str, list[str]]:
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

    async def main() -> bool | str:
        async with BackloggdBrowser(state_file=state) as browser:
            assert browser._context is not None
            await browser._context.route("**/*", serve)
            return await browser.set_status(URL, status, unless)

    return asyncio.run(main()), posts


def test_clicks_the_button_for_the_requested_status(tmp_path: Path) -> None:
    changed, posts = _run(tmp_path, "Backlog")
    assert changed is True
    assert posts == ["backlog"]


def test_active_status_is_not_clicked_again(tmp_path: Path) -> None:
    changed, posts = _run(tmp_path, "Wishlist", active="wishlist")
    assert changed is False
    assert posts == []


def test_nothing_is_clicked_when_a_blocking_status_is_set(tmp_path: Path) -> None:
    changed, posts = _run(
        tmp_path, "Backlog", active="played", unless=("Played", "Playing")
    )
    assert changed == "Played"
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


def _list_page(titles: tuple[str, ...], checked: bool) -> str:
    entries = "".join(
        f'<input type="checkbox" id="box{i}" {"checked" if checked else ""}>'
        f'<label class="list-entry" for="box{i}"><p class="list-entry-title">{title}</p></label>'
        for i, title in enumerate(titles)
    )
    save = "fetch('/api/list/quick/1', {method: 'POST', body: document.querySelector(':checked').id})"
    return (
        '<html><body><div class="fc-consent-root"></div><button id="add-to-list">Manage</button>'
        f'<div id="list-container">{entries}</div>'
        f'<button id="add-to-list-save" onclick="{save.replace(chr(34), "&quot;")}">Save</button>'
        "</body></html>"
    )


def _add(
    tmp_path: Path,
    name: str,
    titles: tuple[str, ...] = ("Other", "Test"),
    checked: bool = False,
) -> tuple[bool, list[str]]:
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"cookies": [], "origins": []}))
    posts: list[str] = []

    async def serve(route: Route) -> None:
        if route.request.method == "POST":
            posts.append(route.request.post_data or "")
            await route.fulfill(body="")
        else:
            await route.fulfill(
                content_type="text/html", body=_list_page(titles, checked)
            )

    async def main() -> bool:
        async with BackloggdBrowser(state_file=state) as browser:
            assert browser._context is not None
            await browser._context.route("**/*", serve)
            return await browser.add_to_list(URL, name)

    return asyncio.run(main()), posts


def test_adds_to_the_named_list_ignoring_case(tmp_path: Path) -> None:
    assert _add(tmp_path, "test") == (True, ["box1"])


def test_game_already_on_list_is_not_unticked(tmp_path: Path) -> None:
    assert _add(tmp_path, "Test", checked=True) == (False, [])


@pytest.mark.parametrize("titles", [("Other",), ("Test", "test")])
def test_missing_or_ambiguous_list_raises(
    tmp_path: Path, titles: tuple[str, ...]
) -> None:
    with pytest.raises(BackloggdSessionError, match="list"):
        _add(tmp_path, "Test", titles=titles)


def test_inspect_reads_the_rating_and_statuses_without_clicking(tmp_path: Path) -> None:
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"cookies": [], "origins": []}))
    body = _page("backlog").replace(
        "<body>", '<body><script>{"ratingValue": "1.73"}</script>'
    )

    async def serve(route: Route) -> None:
        assert route.request.method == "GET"
        await route.fulfill(content_type="text/html", body=body)

    async def main() -> tuple[float | None, tuple[str, ...]]:
        async with BackloggdBrowser(state_file=state) as browser:
            assert browser._context is not None
            await browser._context.route("**/*", serve)
            return await browser.inspect(URL)

    assert asyncio.run(main()) == (1.73, ("Backlog",))
