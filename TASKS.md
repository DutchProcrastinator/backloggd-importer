# TASKS.md — Project State & Continuity Tracker

## Current Focus
Phase 0: Playwright spike — prove that a saved Backloggd session can set a game's status.

## Immediate Next Steps
1. Write a standalone Playwright script that logs in headful once and saves `storage_state.json` (gitignored).
2. Use that session to open one game page on Backloggd and set its status to `Played`.
3. Record the selectors and flow in `DECISIONS.md` or the README.
4. Scaffold the backend (FastAPI + SQLite queue + `/api/status`).

## Active Bugs / Blockers
- None.

## Recently Completed
- [2026-12-12] Initialized project scaffold and repository.
