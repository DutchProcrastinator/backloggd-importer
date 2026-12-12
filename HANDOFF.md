# HANDOFF.md

## Completed
- Phase 0 Playwright spike `scripts/spike_backloggd.py`: login, dump, set-status. Played set and verified end-to-end (exit 0).
- Backend scaffold: `backend/app.py` (`GET /api/status`, `POST /api/jobs`, default port 8787), `backend/queue.py` (stdlib SQLite queue with `enqueue`, `claim_next`, `set_status`), `backend/requirements.txt`.
- Worker loop: `backend/worker.py` (`process_next`, `run_worker`). Claims the oldest pending job, runs an injected async handler, marks `done` or `failed`, waits 1.5 s between games.
- Tests: `tests/conftest.py` (shared temp-DB client fixture), `tests/test_api_status.py`, `tests/test_api_jobs.py`, `tests/test_worker.py`.

## Current State
- Lint and tests pass: ruff on `backend tests scripts`; pytest 10 passing (one Starlette deprecation warning).
- Worker is not yet wired to Playwright. The handler is injected, so the loop is tested with fake handlers only.
- Jobs stuck in `running` after a crash are not reset automatically.
- Spike handles only Played; Playing/Backlog/Wishlist use a different menu, not implemented.
- No Steam/IGDB resolution, no real Backloggd handler, no frontend.

## Next Step
- Wire a real Playwright handler into `backend/worker.py` (reuse the spike's set-status logic from `scripts/spike_backloggd.py`), and start `run_worker` from the app lifespan.
- Files: `backend/worker.py`, `scripts/spike_backloggd.py` (extract shared code), tests in `tests/`.
