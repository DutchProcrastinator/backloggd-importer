# SPDX-License-Identifier: GPL-3.0-or-later
"""Phase 0 Playwright spike: prove a saved Backloggd session can set a game's status.

Usage:
  python scripts/spike_backloggd.py login
      Opens a headful browser on Backloggd. Log in by hand, then press Enter
      in the terminal. The session is saved to storage_state.json (gitignored).

  python scripts/spike_backloggd.py dump --url https://www.backloggd.com/games/<slug>/
      Opens the game page with the saved session and prints candidate status
      controls (buttons/links/selects) so selectors can be recorded.

  python scripts/spike_backloggd.py set-status --url <game url> --status Played
      Sets the status on the game page using the selectors below.

Cookies and session data are never printed.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from pathlib import Path
from typing import Final

from playwright.async_api import Browser, BrowserContext, Page, async_playwright
from playwright.async_api import Error as PlaywrightError

BASE_URL: Final[str] = "https://www.backloggd.com"
LOGIN_URL: Final[str] = f"{BASE_URL}/users/sign_in/"
STATE_FILE: Final[Path] = Path(__file__).resolve().parent.parent / "storage_state.json"
RATE_LIMIT_SECONDS: Final[float] = 1.5
# Only Played opens the modal this spike drives; backend/backloggd.py handles all four statuses.
VALID_STATUSES: Final[tuple[str, ...]] = ("Played",)

# Status buttons seen in `dump` on a game page (logged in). The page has two copies
# of each; the first visible one is clicked. Saving is not yet confirmed on the site.
STATUS_BUTTON_SELECTOR: Final[str] = "button.button-link.btn-play"


async def _launch(headless: bool) -> tuple[Browser, BrowserContext]:
    pw = await async_playwright().start()
    browser = await pw.chromium.launch(headless=headless)
    if STATE_FILE.exists():
        context = await browser.new_context(storage_state=str(STATE_FILE))
    else:
        context = await browser.new_context()
    return browser, context


async def cmd_login() -> int:
    browser, context = await _launch(headless=False)
    page = await context.new_page()
    await page.goto(LOGIN_URL)
    print("Log in to Backloggd in the opened window.")
    input("Press Enter here once you are logged in... ")
    await context.storage_state(path=str(STATE_FILE))
    await browser.close()
    print(f"Session saved to {STATE_FILE.name} (gitignored).")
    return 0


async def cmd_dump(url: str) -> int:
    browser, context = await _launch(headless=True)
    page = await context.new_page()
    await page.goto(url, wait_until="domcontentloaded")
    candidates = page.locator("button, a, select, [role=button], [role=menuitem]")
    count = await candidates.count()
    print(f"Candidate controls on {url}:")
    for i in range(count):
        el = candidates.nth(i)
        text = (await el.inner_text()).strip().replace("\n", " ")
        if not text:
            continue
        tag = await el.evaluate("e => e.tagName.toLowerCase()")
        el_id = await el.get_attribute("id") or ""
        cls = await el.get_attribute("class") or ""
        print(f"  <{tag} id={el_id!r} class={cls!r}> {text[:80]}")
    await browser.close()
    return 0


async def _dismiss_consent(page: Page) -> None:
    """Remove the Google overlay and dismiss Backloggd's analytics banner if they show.

    The Google overlay returns on every visit and can be invisible yet still block
    clicks, so it is removed from the DOM rather than clicked.
    """
    try:
        await page.locator(".fc-consent-root").first.wait_for(
            state="attached", timeout=5_000
        )
        await page.evaluate(
            "() => document.querySelectorAll('.fc-consent-root, .fc-dialog-overlay')"
            ".forEach(e => e.remove())"
        )
        print("Removed Google consent overlay.")
    except PlaywrightError:
        print("No Google consent overlay appeared.")
    disagree = page.get_by_role("button", name="Disagree", exact=True)
    if await disagree.count() > 0 and await disagree.first.is_visible():
        await disagree.first.click()


async def _status_buttons_state(page: Page) -> list[str]:
    """Return play_type of each status button; the active one is expected to differ."""
    buttons = page.locator(STATUS_BUTTON_SELECTOR)
    out: list[str] = []
    for i in range(await buttons.count()):
        el = buttons.nth(i)
        text = (await el.inner_text()).strip()
        play_type = await el.get_attribute("play_type") or ""
        out.append(f"{text}: play_type={play_type!r}")
    return out


async def _open_status_menu(page: Page, status: str) -> None:
    """Click the status button, which opens a menu of states, and list its options.

    The menu is not yet used to pick a state: its markup is still unknown.
    """
    await _dismiss_consent(page)
    print("Before:", *await _status_buttons_state(page), sep="\n  ")
    button = page.locator(f"{STATUS_BUTTON_SELECTOR}:visible", has_text=status).first
    await button.click()
    await asyncio.sleep(1)
    options = page.locator(
        ":visible",
        has_text=re.compile(
            r"^(Played|Playing|Backlog|Wishlist|Abandoned|Shelved|Beaten)$"
        ),
    )
    count = await options.count()
    print("After:", *await _status_buttons_state(page), sep="\n  ")
    print(f"Visible menu candidates after clicking {status}: {count}")
    for i in range(min(count, 30)):
        el = options.nth(i)
        tag = await el.evaluate("e => e.tagName.toLowerCase()")
        cls = await el.get_attribute("class") or ""
        text = (await el.inner_text()).strip()
        print(f"  <{tag} class={cls!r}> {text}")


async def _active_state(page: Page) -> str:
    """Return the status whose button has a non-empty play_type ('' if none)."""
    buttons = page.locator(STATUS_BUTTON_SELECTOR)
    for i in range(await buttons.count()):
        el = buttons.nth(i)
        if await el.get_attribute("play_type"):
            return (await el.inner_text()).strip()
    return "none"


async def _select_status(page: Page, status: str) -> None:
    """Pick a sub-state in the 'Set your played status' modal, then wait for the page to update.

    Options are div.play-type-option with a title (Played, Completed, Retired, Shelved, Abandoned).
    The modal overlay is not clicked: only the option itself.
    """
    option = page.locator(
        f'#quick-play-type-modal .play-type-option[title="{status}"]'
    ).first
    await option.click()
    await asyncio.sleep(2)
    await page.wait_for_load_state("domcontentloaded")


async def cmd_set_status(url: str, status: str) -> int:
    if status not in VALID_STATUSES:
        print(f"Status must be one of {VALID_STATUSES}", file=sys.stderr)
        return 2
    if not STATE_FILE.exists():
        print("No storage_state.json. Run `login` first.", file=sys.stderr)
        return 2
    browser, context = await _launch(headless=True)
    page = await context.new_page()
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(RATE_LIMIT_SECONDS)
    try:
        await _open_status_menu(page, status)
        await _select_status(page, status)
    except PlaywrightError as exc:  # spike: report the failure, do not hide it
        print(f"FAILED to set status: {type(exc).__name__}: {exc}", file=sys.stderr)
        await page.screenshot(path="spike_failure.png")
        print("Screenshot saved to spike_failure.png", file=sys.stderr)
        await browser.close()
        return 1
    active = await _active_state(page)
    await browser.close()
    print(f"Set {status} on {url}. Active per play_type: {active}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login")
    dump = sub.add_parser("dump")
    dump.add_argument("--url", required=True)
    setp = sub.add_parser("set-status")
    setp.add_argument("--url", required=True)
    setp.add_argument("--status", required=True)
    args = parser.parse_args()

    if args.cmd == "login":
        return asyncio.run(cmd_login())
    if args.cmd == "dump":
        return asyncio.run(cmd_dump(args.url))
    return asyncio.run(cmd_set_status(args.url, args.status))


if __name__ == "__main__":
    raise SystemExit(main())
