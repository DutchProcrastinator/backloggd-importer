# HANDOFF.md

## Completed
- All four statuses, Steam URLs, web UI, retry, match review, offline handling, lists (earlier sessions).
- Steam library and wishlist import: preview, select, queue (`backend/steam.py`, `frontend/src/SteamImport.tsx`).

## Current State
- Ruff, 71 pytest and `npm run build` pass. UI checked in a browser with fake Steam replies.
- Live on a public profile the user supplied: library (25 games) and wishlist (92, 1 unnamed) fetch and queue into a temp database; a sample of 20 each matched 19/20 and 20/20.
- 13,500 fake games: fetch, draw and select under 1 s, queueing about 2.5 s.
- Synced live: three Steam library games set to Backlog on the logged-in account and confirmed by a second pass.
- Restart a running backend and worker to pick up the changes (the database migrates itself).

## Next Step
- Possible: cancel/clear pending jobs, so a large mistaken import can be undone.
- Files: `backend/queue.py`, `backend/app.py`, `frontend/src/App.tsx`.
