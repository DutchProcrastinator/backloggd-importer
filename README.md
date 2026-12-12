# Backloggd Auto-Importer

A local web app that takes game titles or Steam URLs, resolves them through **Steam → IGDB → Backloggd**, and adds them to your Backloggd profile with a status (`Played`, `Playing`, `Backlog`, `Wishlist`) and/or a list.

Backloggd has no public API, so syncing uses Playwright with your saved session. Items that can't be matched automatically wait in a persistent queue for manual resolution or retry.

## Planned scope
- Import from pasted titles or Steam URLs/AppIDs
- Fuzzy matching with a human-review fallback
- Persistent SQLite queue with states (pending, running, needs input, ready, done, failed)
- Offline-tolerant: Steam/IGDB work continues when Backloggd is down
- Steam wishlist and library import, with a preview before anything is queued

## Tech stack
- Backend: Python 3.11+, FastAPI, Uvicorn, SQLite, httpx, rapidfuzz, Playwright
- Frontend: React, Vite, TypeScript, Tailwind CSS

## Setup
1. Copy `.env.example` to `.env` and fill in `STEAM_API_KEY`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET` (the file explains where to get each key).
2. Install backend dependencies (`backend/requirements.txt`) and Playwright Chromium.
3. Build the web UI: `cd frontend && npm install && npm run build`.
4. Log in to Backloggd once with `python scripts/spike_backloggd.py login` to save `storage_state.json`.
5. Run `python -m backend.app` and, in a second terminal, `python -m backend.worker`. Open http://127.0.0.1:8787.

Paste titles into the web page, pick a status and add them; failed jobs show the reason and can be retried. A title without a confident IGDB match shows as `needs input`: pick one of the suggested games, or type a better title or Steam URL. If Backloggd is unreachable, matched games wait as `ready` while the rest are still matched, and syncing is retried every minute. Or queue a game with `POST /api/jobs`, for example `{"title": "Celeste", "status": "Backlog"}`. `status` is `Played` (default), `Playing`, `Backlog` or `Wishlist`. `title` can also be a Steam game URL (`https://store.steampowered.com/app/504230/`) or `steam:504230`. A status that is already set is left as it is.

To import from Steam, enter your profile URL or SteamID under **Import from Steam**, pick Library or Wishlist and press Fetch. Nothing is queued until you select games and press Queue; they get the status and list chosen above the Steam section. A library can be filtered by played or never played. Importing again skips games already queued with the same status and list. This needs `STEAM_API_KEY`, and Steam's "Game details" privacy setting must allow the library or wishlist to be read (Public is the safe choice).

To also add games to a list, type the name of a list that already exists on your profile (or send `"list_name"`). Choose `No status` (`"status": null`) to only add them to the list. The importer never creates lists or removes games from them.

## Project docs
- `AGENTS.md` — rules for AI agents working in this repo
- `TASKS.md` — current focus and next steps
- `DECISIONS.md` — architecture decision log
- `HANDOFF.md` — session handoff notes

## License
GPL-3.0-or-later. See `LICENSE`.
