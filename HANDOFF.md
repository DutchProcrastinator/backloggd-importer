# HANDOFF.md

## Completed
- Core import: Steam URLs and titles through Steam → IGDB → Backloggd, all four statuses, web UI, retry, match review, offline handling, lists.
- Steam library and wishlist import with preview and selection (`backend/steam.py`, `frontend/src/SteamImport.tsx`).
- Import from a pasted or saved web page (lestrades.com bundles), skipping played games (`frontend/src/pastedPage.ts`, `backend/app.py`).
- Service status dots; Early Access warning; Backloggd rating check is opt-in.
- Low-rating warnings (Settings tab), "already there" notes, import summary.
- Needs attention tab, remove/cancel queued jobs, ban list, Steam names and DLC warnings.
- Web UI split into "Titles and URLs" and "Steam import" tabs with a shared queue.
- Queue: Clear queue button (keeps running and stuck games). Web page moved to its own tab; Steam tab is library/wishlist only. Found games link to Steam store pages.
- List names: the worker reads your Backloggd list names into a cache (names only), suggested in list fields; Settings shows and refreshes them. Live-read 38 names.
- Fixed: a pasted web page in the titles box now yields its Steam links; games unknown to IGDB (mostly DLC) are left unticked.

## Current State
- Uncommitted: ping ms in service dots; Early Access no longer holds games; DLC off by default (Settings).
- Ruff, 97 pytest and `npm run build` passed.
- Live checks done: Steam library/wishlist fetch and queue, Steam-imported games synced to Backlog, paste import verified on a real bundle (9620), played-game skip verified live.
- lestrades.com serves a bot check, so it is never fetched directly.
- Restart a running backend and worker to pick up changes (the database migrates itself).
- The new tab, remove, ban and suggestions were checked live on a temporary database; no Backloggd sync was run for them.
- To test on the real account: stop backend and worker, move `importer.sqlite3` aside, delete `storage_state.json`, run the spike `login`.

## Next Step
- Test on the real Backloggd account, starting with two or three games, and fix what comes up.
- Files: `backend/worker.py`, `backend/backloggd.py`, `frontend/src/Attention.tsx`.
