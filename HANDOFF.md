# HANDOFF.md

## Completed
- All four statuses (`BackloggdBrowser.set_status`); an already-set status is never clicked.
- Steam URLs and `steam:<id>` resolve through IGDB external games.
- Web UI (`frontend/`), `GET /api/jobs`, retry endpoint, per-job failure reason.
- Fixed the IGDB secret appearing in logged URLs.

## Current State
- Ruff, 42 pytest and `npm run build` pass. Statuses and worker verified on the test profile; UI verified in Chromium.
- Not started: lists, manual match review, offline handling, Steam wishlist/library import.

## Next Step
- Lists: decide how a list is chosen, then inspect the "Manage lists" dialog (`#add-to-list`) on a game page.
- Files: `backend/backloggd.py`, `backend/app.py`, `frontend/src/App.tsx`.
