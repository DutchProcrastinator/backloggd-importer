# HANDOFF.md

## Completed
- Phase 0 Playwright spike `scripts/spike_backloggd.py`: login, dump, set-status. Played set and verified end-to-end (exit 0).
- Backend scaffold: `backend/app.py` (`GET /api/status`, default port 8787), `backend/queue.py` (stdlib SQLite queue), `backend/requirements.txt`, `tests/test_api_status.py`.
- Commits this session: 739f45b, e729479, a766527, bff0d34 (pushed to origin/main).

## Current State
- Working tree clean; all commits pushed.
- Lint and tests pass: ruff on `backend tests scripts`; pytest 2 passing (one Starlette deprecation warning).
- Spike handles only Played; Playing/Backlog/Wishlist use a different menu, not implemented.
- No enqueue endpoint, no Steam/IGDB resolution, no Playwright worker, no frontend.

## Next Step
- Add `POST /api/jobs` to enqueue a title, with a test.
- Files: `backend/app.py`, `backend/queue.py`, `tests/test_api_status.py` (or a new `tests/test_api_jobs.py`).
