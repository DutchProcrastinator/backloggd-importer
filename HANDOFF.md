# HANDOFF.md

## Completed
- All four statuses, Steam URLs, web UI, retry (earlier sessions).
- Manual match review: `needs_input` state, candidate buttons, corrected title (`POST /api/jobs/{id}/resolve`).
- Offline handling: `ready` state, IGDB matching continues, sync retried every 60 s.

## Current State
- Ruff, 50 pytest and `npm run build` pass. Review flow checked in Chromium with live IGDB.
- Restart a running backend and worker to pick up the changes (the database migrates itself).
- Not started: lists, Steam wishlist/library import.

## Next Step
- Lists: create one list on the test account (`/u/MyTestAccount/lists/`), then open `#add-to-list` on a game page and record the `#list-container` markup and save request.
- Files: `backend/backloggd.py`, `backend/app.py`, `frontend/src/App.tsx`.
