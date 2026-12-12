# HANDOFF.md

## Completed
- Phase 0 Playwright spike `scripts/spike_backloggd.py`: login, dump, set-status. Played set and verified end-to-end (exit 0).
- Backend scaffold: `backend/app.py` (`GET /api/status`, `POST /api/jobs`, default port 8787), `backend/queue.py` (stdlib SQLite queue with `enqueue`, `claim_next`, `set_status`), `backend/requirements.txt`.
- IGDB lookup `backend/igdb.py`: `IGDBClient.find_game(title)` (Twitch token cached, exact then fuzzy match; expands GTA and Roman numerals) returns `GameMatch` with `backloggd_url`.
- Worker loop: `backend/worker.py` (`process_next`, `run_worker`). Claims the oldest pending job, runs an injected async handler, marks `done` or `failed`, waits 1.5 s between games.
- Tests: `tests/conftest.py` (shared temp-DB client fixture), `tests/test_api_status.py`, `tests/test_api_jobs.py`, `tests/test_worker.py`.

## Current State
- Lint and tests pass: ruff on `backend tests scripts`; pytest 17 passing (one Starlette deprecation warning).
- IGDB client verified live for Hades, GTA VI, Celeste (credentials in `.env`).
- Worker is not yet wired to Playwright. The handler is injected, so the loop is tested with fake handlers only.
- Jobs stuck in `running` after a crash are not reset automatically.
- Spike handles only Played; Playing/Backlog/Wishlist use a different menu, not implemented.
- No Steam/IGDB resolution, no real Backloggd handler, no frontend.

## Next Step
- Wire the worker to IGDB + Playwright: resolve title via `IGDBClient.find_game`, then set Played on `GameMatch.backloggd_url` using the spike logic in `scripts/spike_backloggd.py`.
- Copy `.env.example` to `.env` and fill in the keys (instructions are in the file), then test live IGDB.
- Files: `backend/worker.py`, `backend/igdb.py`, `scripts/spike_backloggd.py`.
