# SPDX-License-Identifier: GPL-3.0-or-later
"""Backloggd browser automation: sets statuses and list entries with the saved session.

One instance owns one Playwright browser (single worker, per DECISIONS.md).
Played, Playing, Backlog and Wishlist are independent toggle buttons, so a status that
is already set is never clicked again (that would switch it off).
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from types import TracebackType
from typing import Final, Self

from playwright.async_api import (
    Browser,
    BrowserContext,
    Locator,
    Page,
    Playwright,
    Response,
    async_playwright,
)
from playwright.async_api import Error as PlaywrightError

BASE_URL: Final[str] = "https://www.backloggd.com"
STATE_FILE: Final[Path] = Path(__file__).resolve().parent.parent / "storage_state.json"
# A game page whose add-to-list dialog lists the account's lists. Any game page would do.
LIST_PROBE_URL: Final[str] = f"{BASE_URL}/games/celeste/"
STATUSES: Final[tuple[str, ...]] = ("Played", "Playing", "Backlog", "Wishlist")
ACTIVE_CLASS: Final[str] = "btn-play-fill"
# The average in the game page's structured data, out of 5. Absent for unrated games.
RATING: Final[re.Pattern[str]] = re.compile(r'"ratingValue":\s*"?(\d+(?:\.\d+)?)')
log = logging.getLogger(__name__)


class BackloggdSessionError(RuntimeError):
    """Raised when the saved session is missing or the page does not behave as expected."""


class BackloggdOfflineError(BackloggdSessionError):
    """Raised when Backloggd cannot be reached or answers with a server error."""


class BackloggdBrowser:
    def __init__(self, *, headless: bool = True, state_file: Path = STATE_FILE) -> None:
        self._headless = headless
        self._state_file = state_file
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None

    async def __aenter__(self) -> Self:
        if not self._state_file.exists():
            raise BackloggdSessionError(
                "No storage_state.json. Run the spike `login` first."
            )
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(headless=self._headless)
        self._context = await self._browser.new_context(
            storage_state=str(self._state_file)
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._browser is not None:
            await self._browser.close()
        if self._pw is not None:
            await self._pw.stop()

    async def set_status(
        self, url: str, status: str, unless: tuple[str, ...] = ()
    ) -> bool | str:
        """Set a status on the game page. Return False if it was already set.

        If a status in `unless` is set, nothing is clicked and its name is returned.

        The click is confirmed by the server's JSON reply to the `/log/` request.
        """
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}, got {status!r}")
        async with self._game_page(url, f"set {status!r}") as page:
            if await _is_active(page, status):
                return False
            for other in unless:
                if await _is_active(page, other):
                    return other
            container = _status_button(page, status)
            async with page.expect_response(_is_log_post, timeout=15_000) as reply:
                await container.locator("button.btn-play").click()
            response = await reply.value
            _raise_if_server_error(response)
            body = await response.json()
            if body.get("action") is not True:
                raise BackloggdSessionError(
                    f"Backloggd did not confirm {status!r}: {body!r}"
                )
            return True

    async def inspect(self, url: str) -> tuple[float | None, tuple[str, ...]]:
        """The game's average rating and the statuses already set on it. Changes nothing."""
        async with self._game_page(url, "read the rating") as page:
            found = RATING.search(await page.content())
            active = [s for s in STATUSES if await _is_active(page, s)]
            return (float(found.group(1)) if found else None), tuple(active)

    async def list_names(self) -> list[str]:
        """The names of your lists, read from the add-to-list dialog. Nothing is saved.

        Any game page shows the dialog, so a fixed one is used. The dialog is closed again
        without ticking anything.
        """
        async with self._game_page(LIST_PROBE_URL, "read your list names") as page:
            await page.locator("#add-to-list:visible").first.click()
            await page.locator(
                "#list-container label.list-entry, #list-container a[href$='/lists/']"
            ).first.wait_for(state="attached", timeout=15_000)
            names = await page.locator(
                "#list-container label.list-entry .list-entry-title"
            ).all_inner_texts()
            await page.keyboard.press("Escape")
            return [name.strip() for name in names if name.strip()]

    async def add_to_list(self, url: str, list_name: str) -> bool:
        """Add the game to an existing list. Return False if it is already on it.

        Lists are matched by name, ignoring case; this never creates or unticks one.
        """
        async with self._game_page(url, f"add to list {list_name!r}") as page:
            await page.locator("#add-to-list:visible").first.click()
            # The list entries load after the dialog opens; an account without lists gets a link.
            await page.locator(
                "#list-container label.list-entry, #list-container a[href$='/lists/']"
            ).first.wait_for(state="attached", timeout=15_000)
            entries = page.locator("#list-container label.list-entry")
            titles = await entries.locator(".list-entry-title").all_inner_texts()
            wanted = list_name.strip().casefold()
            matches = [
                i
                for i, title in enumerate(titles)
                if title.strip().casefold() == wanted
            ]
            if len(matches) != 1:
                problem = "no list" if not matches else "more than one list"
                raise BackloggdSessionError(
                    f"{problem} named {list_name!r} on your profile"
                )
            entry = entries.nth(matches[0])
            box_id = await entry.get_attribute("for")
            if await page.locator(f"#{box_id}").is_checked():
                return False
            await entry.click()
            async with page.expect_response(_is_list_post, timeout=15_000) as reply:
                await page.locator("#add-to-list-save").click()
            response = await reply.value
            _raise_if_server_error(response)
            if not response.ok:
                raise BackloggdSessionError(
                    f"Backloggd refused the list change: {response.status}"
                )
            return True

    @asynccontextmanager
    async def _game_page(self, url: str, action: str) -> AsyncIterator[Page]:
        """Open the game page and turn Playwright failures into session errors."""
        if self._context is None:
            raise BackloggdSessionError(
                "BackloggdBrowser must be used as an async context manager."
            )
        page = await self._context.new_page()
        try:
            try:
                loaded = await page.goto(url, wait_until="domcontentloaded")
            except PlaywrightError as exc:
                raise BackloggdOfflineError(
                    f"could not reach Backloggd: {exc}"
                ) from exc
            if loaded is not None:
                _raise_if_server_error(loaded)
            await _dismiss_consent(page)
            yield page
        except PlaywrightError as exc:
            raise BackloggdSessionError(
                f"could not {action} on {url} (is the session still logged in?): {exc}"
            ) from exc
        finally:
            await page.close()


def _status_button(page: Page, status: str) -> Locator:
    # The page holds hidden mobile copies of each button; only the visible one works.
    return page.locator(
        f".{status.lower()}-btn-container:has(p.log-status-btn-label):visible"
    ).first


async def _is_active(page: Page, status: str) -> bool:
    classes = await _status_button(page, status).get_attribute("class") or ""
    return ACTIVE_CLASS in classes.split()


def _raise_if_server_error(response: Response) -> None:
    if response.status >= 500:
        raise BackloggdOfflineError(f"Backloggd returned {response.status}")


def _is_list_post(response: Response) -> bool:
    return response.request.method == "POST" and "/api/list/quick/" in response.url


def _is_log_post(response: Response) -> bool:
    return response.request.method == "POST" and response.url.rstrip("/").endswith(
        "/log"
    )


async def _dismiss_consent(page: Page) -> None:
    """Remove the Google consent overlay and dismiss the analytics banner if they show."""
    overlay = page.locator(".fc-consent-root").first
    try:
        await overlay.wait_for(state="attached", timeout=5_000)
        await page.evaluate(
            "() => document.querySelectorAll('.fc-consent-root, .fc-dialog-overlay')"
            ".forEach(e => e.remove())"
        )
    except PlaywrightError:  # overlay absent: nothing to remove
        log.debug("no consent overlay to remove")
    disagree = page.get_by_role("button", name="Disagree", exact=True)
    if await disagree.count() > 0 and await disagree.first.is_visible():
        await disagree.first.click()
