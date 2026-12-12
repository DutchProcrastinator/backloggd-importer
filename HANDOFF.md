# HANDOFF.md

## Completed
- Core import: Steam URLs and titles through Steam → IGDB → Backloggd, all four statuses, web UI, retry, match review, offline handling, lists.
- Steam library and wishlist import with preview and selection (`backend/steam.py`, `frontend/src/SteamImport.tsx`).
- Import from a pasted or saved web page (lestrades.com bundles), skipping played games (`frontend/src/pastedPage.ts`, `backend/app.py`).
- Service status dots with ping ms (`frontend/src/ServiceStatus.tsx`); Early Access no longer holds games; DLC off by default (Settings).
- Backloggd rating check is opt-in; low-rating warnings (Settings tab), "already there" notes, import summary.
- Needs attention tab, remove/cancel queued jobs, clear queue (keeps running and stuck games), ban list, Steam names and DLC warnings.
- Web UI split into "Titles and URLs" and "Steam import" tabs with a shared queue; found games link to Steam store pages.
- List names: the worker reads your Backloggd list names into a names-only cache, suggested in list fields; Settings shows and refreshes them.
- Fixed: a pasted web page in the titles box now yields its Steam links; games unknown to IGDB (mostly DLC) are left unticked.
- Files touched this session: `backend/app.py`, `backend/queue.py`, `backend/worker.py`, `frontend/src/SettingsTab.tsx`, `frontend/src/SteamImport.tsx`, `frontend/src/api.ts`, `tests/test_ratings.py`.

## Current State
- Working tree clean; all commits pushed to `origin/main` (latest `6e5d2f6`).
- Ruff clean, 97 pytest passing. `npm run build` not re-run this session.
- Live checks done: Steam library/wishlist fetch and queue, Steam-imported games synced to Backlog, paste import verified on a real bundle, played-game skip verified live.
- The new tab, remove, ban and list-name suggestions were checked on a temporary database; no Backloggd sync was run for them.
- lestrades.com serves a bot check, so it is never fetched directly.
- Restart a running backend and worker to pick up changes (the database migrates itself).

## Next Step
- Test on the real Backloggd account, starting with two or three games, and fix what comes up.
- Files: `backend/worker.py`, `backend/backloggd.py`, `frontend/src/Attention.tsx`.
