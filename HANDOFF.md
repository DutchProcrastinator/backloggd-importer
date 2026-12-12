# HANDOFF.md

## Completed
- All four statuses, Steam URLs, web UI, retry (earlier sessions).
- Manual match review (`needs_input`) and offline handling (`ready`).
- Lists: add to an existing list by name, with or without a status (`BackloggdBrowser.add_to_list`).

## Current State
- Ruff, 58 pytest and `npm run build` pass. Lists verified live on the test profile's "Test" list.
- Restart a running backend and worker to pick up the changes (the database migrates itself).

## Next Step
- Steam wishlist/library import (README marks it "later"); needs the user's SteamID and `STEAM_API_KEY`.
- Files: `backend/app.py`, `backend/igdb.py`, `frontend/src/App.tsx`.
