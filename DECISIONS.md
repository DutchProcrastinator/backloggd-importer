# DECISIONS.md — Architecture Decision Log

- [2026-12-12] Stack: Python 3.11+ FastAPI backend with SQLite queue, React + Vite + TypeScript + Tailwind frontend — matches the blueprint and keeps the queue local and simple.
- [2026-12-12] Playwright spike before Steam/IGDB work — Backloggd has no API, so the browser automation is the main project risk.
- [2026-12-12] Match via IGDB only; use IGDB's external-games lookup for Steam app IDs — IGDB provides the slug needed for the Backloggd URL, so the Steam Store search step is redundant.
- [2026-12-12] One Playwright worker drains the queue — avoids concurrent browser sessions against Backloggd.
- [2026-12-12] Spike uses headful manual login saved to `storage_state.json` — avoids storing credentials in code or env; the session file stays gitignored.
- [2026-12-12] Phase 0 selectors are placeholders until verified live — no reliable Backloggd DOM knowledge yet; `dump` subcommand exists to discover them.
- [2026-12-12] Spike dismisses the Google Funding Choices consent overlay (`.fc-consent-root`) by clicking "Do not consent" if shown — it intercepts clicks on the live site; rejecting is the minimal-consent choice.
- [2026-12-12] Spike dismisses Backloggd's analytics banner ("Disagree") too, and drops the `networkidle` wait (the page never reaches it). Status success is checked by printing the button class before and after the click, because the class that marks it active is not yet known.
- [2026-12-12] Class-based check did not change after the click (class stayed `button-link btn-play mx-auto`), so the spike does not confirm the status. Next: find the real active-state marker or verify by screenshot. Clicking an already-active status might toggle it off, so re-run carefully.
- [2026-12-12] The status button opens a state menu (Played, Playing, Backlog, Wishlist, plus others such as Abandoned, Shelved) instead of setting the state. The spike now opens the menu and lists its options without choosing one, so the menu markup can be recorded first.
- [2026-12-12] Active status is marked by the status button's `play_type` attribute: `completed` on Played when active, `""` when not. The Google consent overlay is removed from the DOM instead of clicked, because it can be invisible and still block clicks.
- [2026-12-12] Menu options are `p.log-status-btn-label` elements inside the status menu. Spike selects one by exact text and reports the active state from `play_type`. Not yet run live with a selection, since Played is already active.
- [2026-12-12] The Played status button opens a "Set your played status" modal (#quick-play-type-modal) with options Played, Completed, Retired, Shelved, Abandoned, each a div.play-type-option[title]. The `filled` class and `play_type` mark the active one. Completed was active on the test game, so choosing Played downgrades it.
- [2026-12-12] Spike live run set Played via the modal: play_type went from `completed` to `played` (verified by read-only reload). The script crashed reading the state immediately after the click, so it now waits for domcontentloaded first.
- [2026-12-12] Spike readback happens before `browser.close()` — reading from a closed page raised TargetClosedError, so the state is captured first.
- [2026-12-12] Queue uses stdlib `sqlite3` (no SQLAlchemy) — the schema is one table; an ORM adds a dependency with no benefit yet.
- [2026-12-12] Backend deps in `backend/requirements.txt` (fastapi, uvicorn, httpx, pytest); rapidfuzz deferred until matching code needs it.
- [2026-12-12] `Annotated[..., Depends(...)]` for FastAPI dependencies — satisfies ruff B008 without disabling the rule.
