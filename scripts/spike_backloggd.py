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
import sys
from pathlib import Path
from typing import Final

from playwright.async_api import Browser, BrowserContext, Page, async_playwright
from playwright.async_api import Error as PlaywrightError

BASE_URL: Final[str] = "https://www.backloggd.com"
LOGIN_URL: Final[str] = f"{BASE_URL}/users/sign_in/"
STATE_FILE: Final[Path] = Path(__file__).resolve().parent.parent / "storage_state.json"
RATE_LIMIT_SECONDS: Final[float] = 1.5
VALID_STATUSES: Final[tuple[str, ...]] = ("Played", "Playing", "Backlog", "Wishlist")

# UNVERIFIED selectors: fill in from the `dump` output and record them in DECISIONS.md.
STATUS_CONTROL_SELECTOR: Final[str] = "text=Add to Played"  # placeholder
STATUS_OPTION_TEMPLATE: Final[str] = "text={status}"  # placeholder
STATUS_SAVED_SELECTOR: Final[str] = ".flash-notice"  # placeholder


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


async def _set_status(page: Page, status: str) -> None:
    await page.locator(STATUS_CONTROL_SELECTOR).first.click()
    await page.locator(STATUS_OPTION_TEMPLATE.format(status=status)).first.click()
    await page.locator(STATUS_SAVED_SELECTOR).first.wait_for(timeout=10_000)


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
        await _set_status(page, status)
    except PlaywrightError as exc:  # spike: report the failure, do not hide it
        print(f"FAILED to set status: {type(exc).__name__}: {exc}", file=sys.stderr)
        await page.screenshot(path="spike_failure.png")
        print("Screenshot saved to spike_failure.png", file=sys.stderr)
        await browser.close()
        return 1
    await browser.close()
    print(f"Status set to {status} on {url}")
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
