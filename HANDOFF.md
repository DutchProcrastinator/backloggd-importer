# HANDOFF.md

## Completed
- Core import: Steam URLs and titles through Steam → IGDB → Backloggd, all four statuses, web UI, retry, match review, offline handling, lists.
- Steam library and wishlist import with preview and selection (`backend/steam.py`, `frontend/src/SteamImport.tsx`).
- Import from a pasted or saved web page (lestrades.com bundles), skipping played games (`frontend/src/pastedPage.ts`, `backend/app.py`).
- Web UI split into "Titles and URLs" and "Steam import" tabs with a shared queue.
- Fixed: a pasted web page in the titles box now yields its Steam links; games unknown to IGDB (mostly DLC) are left unticked.

## Current State
- Working tree clean; `main` is in sync with `origin/main`.
- Ruff, 76 pytest and `npm run build` passed at the last commit.
- Live checks done: Steam library/wishlist fetch and queue, Steam-imported games synced to Backlog, paste import verified on a real bundle (9620), played-game skip verified live.
- lestrades.com serves a bot check, so it is never fetched directly.
- Restart a running backend and worker to pick up changes (the database migrates itself).
- Known gap: queued jobs cannot be cancelled from the UI.

## Next Step
- Add cancel/clear for pending jobs so a large mistaken import can be undone.
- Files: `backend/queue.py`, `backend/app.py`, `frontend/src/App.tsx`.
