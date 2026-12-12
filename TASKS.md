# TASKS.md — Project State & Continuity Tracker

## Current Focus
Phase 0: Playwright spike — prove that a saved Backloggd session can set a game's status.

## Immediate Next Steps
1. [x] Write a standalone Playwright script (`scripts/spike_backloggd.py`) with `login`, `dump`, `set-status` subcommands.
2. [x] Run `login` headful once to create `storage_state.json` (gitignored).
3. [x] Find selectors via `dump`: status button `button.button-link.btn-play`; Played opens the `#quick-play-type-modal` options (`div.play-type-option[title]`); active marked by `play_type`.
4. [x] Set Played on GTA VI via the modal (play_type `completed` -> `played`, verified read-only).
5. [ ] Re-run `set-status` once end-to-end to confirm the script's own readback works after the reload fix.
6. [ ] Scaffold the backend (FastAPI + SQLite queue + `/api/status`).

## Active Bugs / Blockers
- Spike's readback crashed once right after a click (page still reloading); fixed by waiting for domcontentloaded, not yet re-run end-to-end.
- Spike marks only Played; other statuses (Playing/Backlog/Wishlist) use a different menu, not implemented.

## Recently Completed
- [2026-12-12] Set Played on GTA VI through the spike (modal selection verified).
- [2026-12-12] Wrote Phase 0 spike script (`scripts/spike_backloggd.py`); lint clean with ruff; Playwright Chromium installed in `.venv`.
- [2026-12-12] Initialized project scaffold and repository.
