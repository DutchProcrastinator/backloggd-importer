# Backloggd Auto-Importer

A local web app that takes game titles or Steam URLs, resolves them through **Steam → IGDB → Backloggd**, and adds them to your Backloggd profile with a status (`Played`, `Playing`, `Backlog`, `Wishlist`) and/or a list.

Backloggd has no public API, so syncing uses Playwright with your saved session. Items that can't be matched automatically wait in a persistent queue for manual resolution or retry.

## Planned scope
- Import from pasted titles or Steam URLs/AppIDs
- Fuzzy matching with a human-review fallback
- Persistent SQLite queue with states (pending, needs input, ready, synced, failed)
- Offline-tolerant: Steam/IGDB work continues when Backloggd is down
- Later: Steam wishlist and library importers

## Tech stack
- Backend: Python 3.11+, FastAPI, Uvicorn, SQLite, httpx, rapidfuzz, Playwright
- Frontend: React, Vite, TypeScript, Tailwind CSS

## Setup
Backend only; no frontend yet.
1. Copy `.env.example` to `.env` and fill in `STEAM_API_KEY`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET` (the file explains where to get each key).
2. Install backend dependencies (`backend/requirements.txt`) and Playwright Chromium.
3. Log in to Backloggd once with `python scripts/spike_backloggd.py login` to save `storage_state.json`.
4. Run the API on 127.0.0.1 with `python -m backend.app` and the worker with `python -m backend.worker`.

Queue a game with `POST /api/jobs`, for example `{"title": "Celeste", "status": "Backlog"}`. `status` is `Played` (default), `Playing`, `Backlog` or `Wishlist`. `title` can also be a Steam game URL (`https://store.steampowered.com/app/504230/`) or `steam:504230`. A status that is already set is left as it is. Lists are not supported yet.

## Project docs
- `AGENTS.md` — rules for AI agents working in this repo
- `TASKS.md` — current focus and next steps
- `DECISIONS.md` — architecture decision log
- `HANDOFF.md` — session handoff notes

## License
GPL-3.0-or-later. See `LICENSE`.
