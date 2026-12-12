# TASKS.md — Project State & Continuity Tracker

## Current Focus
Phase 0: Playwright spike — prove that a saved Backloggd session can set a game's status.

## Immediate Next Steps
1. [x] Write a standalone Playwright script (`scripts/spike_backloggd.py`) with `login`, `dump`, `set-status` subcommands.
2. [x] Run `login` headful once to create `storage_state.json` (gitignored). Logged in via dump on 2026-12-12.
3. [x] Run `dump` on a game page. Status selector set to `button.button-link.btn-play` (first visible).
4. [ ] Run `set-status --url <game page> --status Played` and confirm the status changes on the site.
5. [ ] Record the verified selectors and flow in `DECISIONS.md`.
6. [ ] Scaffold the backend (FastAPI + SQLite queue + `/api/status`).

## Active Bugs / Blockers
- Status click ran on the live site, but the class check did not change, so Played is not confirmed. Step 4 done for Played: modal selection set play_type to `played` on GTA VI (verified). Next: confirm the script's own readback after the fix, then Phase 0 is complete.

## Recently Completed
- [2026-12-12] Wrote Phase 0 spike script (`scripts/spike_backloggd.py`); lint clean with ruff; Playwright Chromium installed in `.venv`.
- [2026-12-12] Initialized project scaffold and repository.
