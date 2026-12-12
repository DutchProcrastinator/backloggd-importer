# HANDOFF.md

## Completed
- Phase 0 Playwright spike `scripts/spike_backloggd.py`: login, dump, set-status. Played set and verified end-to-end (exit 0).
- Backend scaffold: `backend/app.py` (`GET /api/status`, `POST /api/jobs`, default port 8787), `backend/queue.py` (stdlib SQLite queue with `enqueue`), `backend/requirements.txt`.
- Tests: `tests/conftest.py` (shared temp-DB client fixture), `tests/test_api_status.py`, `tests/test_api_jobs.py`.

## Current State
- Lint and tests pass: ruff on `backend tests scripts`; pytest 5 passing (one Starlette deprecation warning).
- `POST /api/jobs` takes `{"title": str}`, strips it, returns 201 with `{id, title, status: "pending"}`. Blank titles return 422.
- Spike handles only Played; Playing/Backlog/Wishlist use a different menu, not implemented.
- No Steam/IGDB resolution, no Playwright worker, no frontend.

## Next Step
- Build a worker that picks up `pending` jobs (one Playwright worker, 1–2 s between games) and marks them `done`/`failed`.
- Files: `backend/queue.py` (add claim/update helpers), new `backend/worker.py`, tests in `tests/`.
