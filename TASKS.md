# TASKS.md — Project State & Continuity Tracker

## Current Focus
Phase 0: Playwright spike — prove that a saved Backloggd session can set a game's status.

## Immediate Next Steps
1. [x] Write a standalone Playwright script (`scripts/spike_backloggd.py`) with `login`, `dump`, `set-status` subcommands.
2. [x] Run `login` headful once to create `storage_state.json` (gitignored).
3. [x] Find selectors via `dump`: status button `button.button-link.btn-play`; Played opens the `#quick-play-type-modal` options (`div.play-type-option[title]`); active marked by `play_type`.
4. [x] Set Played on GTA VI via the modal (play_type `completed` -> `played`, verified read-only).
5. [x] Re-run `set-status` once end-to-end to confirm the script's own readback works after the reload fix.
6. [x] Scaffold the backend (FastAPI + SQLite queue + `/api/status`).

## Active Bugs / Blockers
- Spike marks only Played; other statuses (Playing/Backlog/Wishlist) use a different menu, not implemented.
- Port 8000 is held by an unrelated process on this machine; the backend smoke test used a free port.

## Recently Completed
- [2026-12-12] Backend scaffold: `backend/app.py` (`GET /api/status`), `backend/queue.py` (stdlib SQLite queue), 2 pytest tests passing, ruff clean.
- [2026-12-12] Fixed spike set-status readback (read play_type before closing browser); end-to-end run exits 0.
- [2026-12-12] Set Played on GTA VI through the spike (modal selection verified).
- [2026-12-12] Wrote Phase 0 spike script (`scripts/spike_backloggd.py`); lint clean with ruff; Playwright Chromium installed in `.venv`.
- [2026-12-12] Initialized project scaffold and repository.
