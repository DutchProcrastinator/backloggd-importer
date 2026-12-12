# SPDX-License-Identifier: GPL-3.0-or-later
"""Backloggd browser automation: sets a game's status with the saved session.

One instance owns one Playwright browser (single worker, per DECISIONS.md).
Played, Playing, Backlog and Wishlist are independent toggle buttons, so a status that
is already set is never clicked again (that would switch it off).
"""

from __future__ import annotations

import logging
from pathlib import Path
from types import TracebackType
from typing import Final, Self

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    Response,
    async_playwright,
)
from playwright.async_api import Error as PlaywrightError

BASE_URL: Final[str] = "https://www.backloggd.com"
STATE_FILE: Final[Path] = Path(__file__).resolve().parent.parent / "storage_state.json"
STATUSES: Final[tuple[str, ...]] = ("Played", "Playing", "Backlog", "Wishlist")
ACTIVE_CLASS: Final[str] = "btn-play-fill"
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
            raise BackloggdSessionError("No storage_state.json. Run the spike `login` first.")
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(headless=self._headless)
        self._context = await self._browser.new_context(storage_state=str(self._state_file))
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

    async def set_status(self, url: str, status: str) -> bool:
        """Set a status on the game page. Return False if it was already set.

        The click is confirmed by the server's JSON reply to the `/log/` request.
        """
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}, got {status!r}")
        if self._context is None:
            raise BackloggdSessionError("BackloggdBrowser must be used as an async context manager.")
        page = await self._context.new_page()
        try:
            try:
                loaded = await page.goto(url, wait_until="domcontentloaded")
            except PlaywrightError as exc:
                raise BackloggdOfflineError(f"could not reach Backloggd: {exc}") from exc
            if loaded is not None and loaded.status >= 500:
                raise BackloggdOfflineError(f"Backloggd returned {loaded.status}")
            await _dismiss_consent(page)
            # The page holds hidden mobile copies of each button; only the visible one works.
            container = page.locator(
                f".{status.lower()}-btn-container:has(p.log-status-btn-label):visible"
            ).first
            classes = await container.get_attribute("class") or ""
            if ACTIVE_CLASS in classes.split():
                return False
            async with page.expect_response(_is_log_post, timeout=15_000) as reply:
                await container.locator("button.btn-play").click()
            response = await reply.value
            if response.status >= 500:
                raise BackloggdOfflineError(f"Backloggd returned {response.status}")
            body = await response.json()
            if body.get("action") is not True:
                raise BackloggdSessionError(f"Backloggd did not confirm {status!r}: {body!r}")
            return True
        except PlaywrightError as exc:
            raise BackloggdSessionError(
                f"could not set {status!r} on {url} (is the session still logged in?): {exc}"
            ) from exc
        finally:
            await page.close()


def _is_log_post(response: Response) -> bool:
    return response.request.method == "POST" and response.url.rstrip("/").endswith("/log")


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
