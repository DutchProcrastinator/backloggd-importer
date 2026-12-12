# HANDOFF.md

## Completed
- All four statuses, Steam URLs, web UI, retry, match review, offline handling, lists (earlier sessions).
- Steam library and wishlist import: preview, select, queue (`backend/steam.py`, `frontend/src/SteamImport.tsx`).

## Current State
- Ruff, 71 pytest and `npm run build` pass. UI checked in a browser with fake Steam replies.
- Live: the Steam key header, the profile-name lookup and the IGDB batch names work. Library and wishlist fetch have not been run on a real profile.
- Restart a running backend and worker to pick up the changes (the database migrates itself).

## Next Step
- User fetches their own library and wishlist in the UI and queues a few games; fix what that shows.
- Files: `backend/steam.py`, `backend/app.py`, `frontend/src/SteamImport.tsx`.
