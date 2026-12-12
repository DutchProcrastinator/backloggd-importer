# TASKS.md — Project State & Continuity Tracker

## Current Focus
Phase 0: Playwright spike — prove that a saved Backloggd session can set a game's status.

## Immediate Next Steps
1. [x] Write a standalone Playwright script (`scripts/spike_backloggd.py`) with `login`, `dump`, `set-status` subcommands.
2. [ ] Run `login` headful once to create `storage_state.json` (gitignored). Confirm `LOGIN_URL` is correct.
3. [ ] Run `dump --url <a game page>` and fill in the UNVERIFIED selectors (`STATUS_CONTROL_SELECTOR`, `STATUS_OPTION_TEMPLATE`, `STATUS_SAVED_SELECTOR`) in the script.
4. [ ] Run `set-status --url <game page> --status Played` and confirm the status changes on the site.
5. [ ] Record the verified selectors and flow in `DECISIONS.md`.
6. [ ] Scaffold the backend (FastAPI + SQLite queue + `/api/status`).

## Active Bugs / Blockers
- Selectors and login URL in `scripts/spike_backloggd.py` are unverified placeholders until step 2–3 run against the live site.

## Recently Completed
- [2026-12-12] Wrote Phase 0 spike script (`scripts/spike_backloggd.py`); lint clean with ruff; Playwright Chromium installed in `.venv`.
- [2026-12-12] Initialized project scaffold and repository.
