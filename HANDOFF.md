# HANDOFF.md

## Completed
- Phase 0 Playwright spike in `scripts/spike_backloggd.py` (login / dump / set-status).
- Live findings: consent overlay (Google Funding Choices) removed from DOM each visit; analytics banner dismissed with Disagree; status button opens the "Set your played status" modal (`#quick-play-type-modal`, options `div.play-type-option[title]`); active state read from `play_type` (`played` / `completed` / empty).
- Set Played on Grand Theft Auto VI (`play_type` completed -> played), verified by read-only reload.
- Commits 4b5b2f9 .. 49e08a4 pushed to origin/main.

## Current State
- Spike set-status verified end-to-end: exits 0, Played active per play_type (commit 739f45b fixed reading state after browser close).
- Backend scaffold: `backend/app.py` (`GET /api/status`), `backend/queue.py` (SQLite). Run: `.venv/bin/python -m backend.app` (127.0.0.1:8000; port 8000 may be taken by another process). Tests: `.venv/bin/python -m pytest -q` (2 passing). Verified live on a free port.
- Spike only handles Played; Playing/Backlog/Wishlist use a different menu, not implemented.
- Frontend not started. No job-enqueue endpoints or Playwright worker yet.

## Next Step
- Add `POST /api/jobs` to enqueue a title, plus a test, using `backend/queue.py`.
- Files: `backend/app.py`, `backend/queue.py`, `tests/test_api_status.py`.
