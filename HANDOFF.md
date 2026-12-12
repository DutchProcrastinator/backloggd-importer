# HANDOFF.md

## Completed
- Phase 0 spike `scripts/spike_backloggd.py`: login, dump, set-status (Played verified).
- Backend: `backend/app.py` (`GET /api/status`, `POST /api/jobs`), `backend/queue.py` (SQLite queue: enqueue, claim_next, set_status, requeue_running).
- IGDB lookup `backend/igdb.py`: title to IGDB slug to Backloggd URL; exact then fuzzy match, expands GTA and Roman numerals.
- Browser `backend/backloggd.py`: `BackloggdBrowser.set_played(url)`.
- Worker `backend/worker.py` (`python -m backend.worker`): requeues crashed jobs, then per job resolves IGDB and sets Played; 1.5 s between games.
- `.env.example` with key setup steps; README setup updated.
- Tests: `tests/` (22 passing).

## Current State
- Ruff and pytest pass. Verified end to end on the test profile: Hades and Celeste set Played; an unmatched title is marked failed.
- Only Played is implemented; Playing/Backlog/Wishlist use a different menu.
- No Steam URL resolution, no frontend.
- No uncommitted changes.

## Next Step
- Add Playing/Backlog/Wishlist to `backend/backloggd.py` (menu markup unknown; dump it with `scripts/spike_backloggd.py dump`).
- Files: `backend/backloggd.py`, `scripts/spike_backloggd.py`, `tests/test_import_handler.py`.
