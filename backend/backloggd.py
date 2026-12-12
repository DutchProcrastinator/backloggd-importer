"""Backloggd browser automation: sets a game's status with the saved session.

One instance owns one Playwright browser (single worker, per DECISIONS.md).
Only the Played status is implemented, via the "Set your played status" modal.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from types import TracebackType
from typing import Final, Self

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)
from playwright.async_api import Error as PlaywrightError

BASE_URL: Final[str] = "https://www.backloggd.com"
STATE_FILE: Final[Path] = Path(__file__).resolve().parent.parent / "storage_state.json"
STATUS_BUTTON_SELECTOR: Final[str] = "button.button-link.btn-play"
SUPPORTED_STATUS: Final[str] = "Played"
log = logging.getLogger(__name__)


class BackloggdSessionError(RuntimeError):
    """Raised when the saved session is missing or the page does not behave as expected."""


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

    async def set_played(self, url: str) -> str:
        """Open the game page, set Played, and return the active state read back from the page."""
        if self._context is None:
            raise BackloggdSessionError("BackloggdBrowser must be used as an async context manager.")
        page = await self._context.new_page()
        try:
            await page.goto(url, wait_until="domcontentloaded")
            await _dismiss_consent(page)
            button = page.locator(f"{STATUS_BUTTON_SELECTOR}:visible", has_text=SUPPORTED_STATUS).first
            await button.click()
            await asyncio.sleep(1)
            # Already-played games open the "Set your played status" modal; unplayed games
            # may be set directly with no modal. Pick the option only if the modal shows.
            option = page.locator(
                f'#quick-play-type-modal .play-type-option[title="{SUPPORTED_STATUS}"]'
            ).first
            try:
                await option.click(timeout=3_000)
            except PlaywrightError:
                log.debug("no played-status modal; status set directly")
            await asyncio.sleep(2)
            await page.wait_for_load_state("domcontentloaded")
            active = await _active_state(page)
            if active != SUPPORTED_STATUS:
                raise BackloggdSessionError(f"expected {SUPPORTED_STATUS!r} after click, page shows {active!r}")
            return active
        finally:
            await page.close()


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


async def _active_state(page: Page) -> str:
    """Return the text of the status button whose play_type is set ('none' if unset)."""
    buttons = page.locator(STATUS_BUTTON_SELECTOR)
    for i in range(await buttons.count()):
        el = buttons.nth(i)
        if await el.get_attribute("play_type"):
            return (await el.inner_text()).strip()
    return "none"
