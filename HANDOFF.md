# HANDOFF.md

## Completed
- All four statuses, Steam URLs, web UI, retry, match review, offline handling, lists (earlier sessions).
- Steam library and wishlist import: preview, select, queue (`backend/steam.py`, `frontend/src/SteamImport.tsx`).

- Import Steam games from a pasted or saved web page (main use case: lestrades.com bundles), skipping played games.

## Current State
- Ruff, 76 pytest and `npm run build` pass. UI checked in a browser with fake Steam replies.
- Live on a public profile the user supplied: library (25 games) and wishlist (92, 1 unnamed) fetch and queue into a temp database; a sample of 20 each matched 19/20 and 20/20.
- 13,500 fake games: fetch, draw and select under 1 s, queueing about 2.5 s.
- Synced live: three Steam library games set to Backlog on the logged-in account and confirmed by a second pass.
- lestrades.com serves a bot check, so it is never fetched. Paste import is tested with a sample page, not a real bundle; the played-game skip is verified live.
- Restart a running backend and worker to pick up the changes (the database migrates itself).

## Next Step
- User pastes a real bundle page; fix what that shows.
- Possible: cancel/clear pending jobs, so a large mistaken import can be undone.
- Files: `backend/steam.py`, `backend/app.py`, `frontend/src/SteamImport.tsx`.
