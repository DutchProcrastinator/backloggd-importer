# Backloggd Auto-Importer

A local web app that takes game titles or Steam URLs, resolves them through **Steam → IGDB → Backloggd**, and adds them to your Backloggd profile with a status (`Played`, `Playing`, `Backlog`, `Wishlist`) and/or a list.

Backloggd has no public API, so syncing uses Playwright with your saved session. Items that can't be matched automatically wait in a persistent queue for manual resolution or retry.

## Planned scope
- Import from pasted titles or Steam URLs/AppIDs
- Fuzzy matching with a human-review fallback
- Persistent SQLite queue with states (pending, running, needs input, ready, done, failed)
- Offline-tolerant: Steam/IGDB work continues when Backloggd is down
- Import Steam games from a pasted web page, a library or a wishlist, with a preview first

## Tech stack
- Backend: Python 3.11+, FastAPI, Uvicorn, SQLite, httpx, rapidfuzz, Playwright
- Frontend: React, Vite, TypeScript, Tailwind CSS

## Setup
1. Copy `.env.example` to `.env` and fill in `STEAM_API_KEY`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET` (the file explains where to get each key).
2. Install backend dependencies (`backend/requirements.txt`) and Playwright Chromium.
3. Build the web UI: `cd frontend && npm install && npm run build`.
4. Log in to Backloggd once with `python scripts/spike_backloggd.py login` to save `storage_state.json`.
5. Run `./run.sh` (starts backend and worker; builds the UI if needed), or run `python -m backend.app` and `python -m backend.worker` in two terminals. Open http://127.0.0.1:8787.

Paste titles into the web page, pick a status and add them; failed jobs show the reason and can be retried. A title without a confident IGDB match waits under **Needs attention** (see below). If Backloggd is unreachable, matched games wait as `ready` while the rest are still matched, and syncing is retried every minute. Or queue a game with `POST /api/jobs`, for example `{"title": "Celeste", "status": "Backlog"}`. `status` is `Played` (default), `Playing`, `Backlog` or `Wishlist`. `title` can also be a Steam game URL (`https://store.steampowered.com/app/504230/`) or `steam:504230`. A status that is already set is left as it is.

The web UI has two importer groups sharing one queue: the **General** importer (**Game list**, for any game by title), the **Steam** importers (**Library and wishlist**, and **Web page with Steam links**), and the **Needs attention** column on the right (Settings is the cog at the top). Type one game per line; add a year to pick between games with the same name, e.g. `Dune (1992)` or `Doom (1993)`. A bare name shared by several games goes to **Needs attention** so you can pick one. Nothing is queued until you press Queue. Each found game links to its Steam store page. The list fields suggest your Backloggd list names, cached by the worker (re-read daily, or on **Refresh list names** in Settings; the worker must be running).

- **Web page** tab (for example a lestrades.com bundle): open the page in your browser, press Ctrl+A and Ctrl+C, then paste into the box (a page pasted into the titles box is picked up too and opens this tab). You can also open a page you saved. Every Steam game link is listed; package and bundle links (`/sub/`, `/bundle/`) name no single game and are left out; add those by title. Games IGDB does not know, often DLC, are listed unticked. The app does not download the page itself, because sites such as lestrades block automated visits.
- **Steam library** or **Steam wishlist**: enter your profile URL or SteamID and press Fetch. This needs `STEAM_API_KEY`, and Steam's privacy settings must allow the list to be read.

Games IGDB does not know are shown with their Steam store name and marked `DLC` or `not on IGDB`.

**Warnings.** Before changing anything, the worker holds a game until you choose **Add anyway** if its Steam reviews are `Mostly Negative` or worse. Early Access games are only marked in the import list, never held. In the **Settings** tab you can change the review threshold, turn on a minimum Backloggd rating (off by default, because it loads one extra page per game). Steam DLC is left out of imports unless you turn on **Import DLC** in Settings. A game that already has the chosen status is not held.

The three dots at the top show whether Steam, IGDB and Backloggd answer: green is online, pulsing orange is connecting, red is unreachable. They do not check your Backloggd login.

Above the queue, a line sums up the latest import, for example "Added 6 new games out of 8". A game that already had the status or was already on the list counts as done, says so, and is not counted as new.

The **Needs attention** column holds games that failed or could not be matched. Pick one of the suggested games, type a better title, retry, or **Remove** the game. For Steam apps, **Ban from Steam imports** (also available in the preview list) hides it from future imports; banned apps can be unbanned in the same column. In the queue, **Remove** drops one game, **Cancel all waiting** drops everything not yet synced, and **Clear queue** empties the list except running and stuck games. None of these change anything already on Backloggd.

The status defaults to `Backlog`, with games you have played or are playing left out of it. Importing again skips games already queued with the same status and list.

To also add games to a list, type the name of a list that already exists on your profile (or send `"list_name"`). Choose `No status (list only)` (`"status": null`) to only add them to the list. The importer never creates lists or removes games from them.

## Project docs
- `AGENTS.md` — rules for AI agents working in this repo
- `TASKS.md` — current focus and next steps
- `DECISIONS.md` — architecture decision log
- `HANDOFF.md` — session handoff notes

## License
GPL-3.0-or-later. See `LICENSE`.
