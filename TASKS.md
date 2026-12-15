# TASKS.md — Project State & Continuity Tracker

## Current Focus
Testing on the real Backloggd account.

## Immediate Next Steps
0. [ ] Set the best platform on Backloggd: find the platform selector in the log modal (read-only dump), then `BackloggdBrowser.set_platform` and the worker call.
1. [x] Write a standalone Playwright script (`scripts/spike_backloggd.py`) with `login`, `dump`, `set-status` subcommands.
2. [x] Run `login` headful once to create `storage_state.json` (gitignored).
3. [x] Find selectors via `dump`: status button `button.button-link.btn-play`; Played opens the `#quick-play-type-modal` options (`div.play-type-option[title]`); active marked by `play_type`.
4. [x] Set Played on GTA VI via the modal (play_type `completed` -> `played`, verified read-only).
5. [x] Re-run `set-status` once end-to-end to confirm the script's own readback works after the reload fix.
6. [x] Scaffold the backend (FastAPI + SQLite queue + `/api/status`).

## Active Bugs / Blockers
- Backend default port moved from 8000 (held by an unrelated process here) to 8787.

## Recently Completed
- [2026-12-15] Platform ranking (`backend/platforms.py`) and IGDB platforms on matches; picking the platform on Backloggd is not wired yet (109 pytest total).
- [2026-12-15] `Title (year)` lines pick the right IGDB game (±1 year); same-name titles without a year ask you to choose (102 pytest total).
- [2026-12-12] Service status dots, Early Access warnings, `Mostly Negative` as the default threshold, Backloggd rating check now opt-in (90 pytest total).
- [2026-12-12] Low-rating warnings with thresholds in a Settings tab, "already there" notes and an import summary (89 pytest total).
- [2026-12-12] Needs attention tab, remove/cancel queued jobs, ban Steam apps, Steam names and DLC warnings for apps IGDB does not link (81 pytest total).
- [2026-12-12] Web UI split into two tabs, Titles and URLs and Steam import, sharing one queue.
- [2026-12-12] Fixed: a web page pasted into the titles box counted every line as a game.
- [2026-12-12] Import from a pasted or saved web page, with an option to skip played games (76 pytest total).
- [2026-12-12] Verified Steam import end to end: three library games set to Backlog on Backloggd.
- [2026-12-12] Steam library and wishlist import with preview and selection in the web UI (71 pytest total).
- [2026-12-12] Add games to an existing list, with or without a status; verified live on the test profile's "Test" list.
- [2026-12-12] Manual match review (`needs_input`, candidates or corrected title) and Backloggd-offline handling (`ready`, retried every 60 s).
- [2026-12-12] Web UI in `frontend/` (paste titles, pick status, queue list, retry); failure reasons stored per job (42 pytest total).
- [2026-12-12] Fixed: IGDB `client_secret` was in the token request URL, which the worker logged.
- [2026-12-12] Steam URLs and `steam:<id>` resolve through IGDB external games (40 pytest total).
- [2026-12-12] All four statuses (Played, Playing, Backlog, Wishlist) set by `set_status`, verified live; `POST /api/jobs` takes an optional `status` (29 pytest total).
- [2026-12-12] End-to-end worker run on the test profile: Hades and Celeste set Played, nonexistent title failed. Fixed the browser closing before the queue loop ran.
- [2026-12-12] Worker startup requeues jobs left `running` after a crash (22 pytest total).
- [2026-12-12] Browser module `backend/backloggd.py` sets Played; worker entry point `python -m backend.worker` wires IGDB + browser (21 pytest total). Live set verified on GTA VI.
- [2026-12-12] IGDB lookup `backend/igdb.py` with mocked-HTTP tests (16 pytest total).
- [2026-12-12] Worker loop `backend/worker.py` with injected handler, claim/set_status queue helpers, 3 worker tests (10 pytest total).
- [2026-12-12] Backend scaffold: `backend/app.py` (`GET /api/status`), `backend/queue.py` (stdlib SQLite queue), 2 pytest tests passing, ruff clean.
- [2026-12-12] Fixed spike set-status readback (read play_type before closing browser); end-to-end run exits 0.
- [2026-12-12] Set Played on GTA VI through the spike (modal selection verified).
- [2026-12-12] Wrote Phase 0 spike script (`scripts/spike_backloggd.py`); lint clean with ruff; Playwright Chromium installed in `.venv`.
- [2026-12-12] Initialized project scaffold and repository.
