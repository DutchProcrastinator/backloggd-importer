# HANDOFF.md

## Completed
- Phase 0 Playwright spike `scripts/spike_backloggd.py`: login, dump, set-status. Played set and verified end-to-end (exit 0).
- Backend scaffold: `backend/app.py` (`GET /api/status`, `POST /api/jobs`, default port 8787), `backend/queue.py` (stdlib SQLite queue with `enqueue`, `claim_next`, `set_status`), `backend/requirements.txt`.
- IGDB lookup `backend/igdb.py`: `IGDBClient.find_game(title)` (Twitch token cached, exact then fuzzy match; expands GTA and Roman numerals) returns `GameMatch` with `backloggd_url`.
- Browser: `backend/backloggd.py` (`BackloggdBrowser.set_played(url)`), verified live on GTA VI (returns `Played`).
- Worker: `python -m backend.worker` reads `.env`, resolves each job through IGDB, then sets Played. Worker loop: `backend/worker.py` (`process_next`, `run_worker`). Claims the oldest pending job, runs an injected async handler, marks `done` or `failed`, waits 1.5 s between games.
- Tests: `tests/conftest.py` (shared temp-DB client fixture), `tests/test_api_status.py`, `tests/test_api_jobs.py`, `tests/test_worker.py`.

## Current State
- Lint and tests pass: ruff on `backend tests scripts`; pytest 21 passing (one Starlette deprecation warning).
- IGDB client verified live for Hades, GTA VI, Celeste (credentials in `.env`).
- Jobs stuck in `running` after a crash are not reset automatically.
- Only Played is implemented. Playing/Backlog/Wishlist use a different menu.
- No Steam URL resolution and no frontend.
- The worker has not yet run end-to-end on a queued job.

## Next Step
- Run `python -m backend.worker` against a few real titles (enqueue via `POST /api/jobs`) and watch the queue drain.
- Add statuses beyond Played (Playing/Backlog/Wishlist use a different menu) and a reset for jobs stuck in `running`.
- Files: `backend/backloggd.py`, `backend/worker.py`.
