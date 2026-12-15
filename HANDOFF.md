# HANDOFF.md

## Completed
- `Title (year)` lines (also `[year]`) pick the right IGDB game, ±1 year; a bare name shared by several games goes to Needs attention (`backend/igdb.py`, `tests/test_igdb.py`).
- Platform ranking in `backend/platforms.py` (PC > home console > handheld; newer generation wins; then your picks and Sony > Nintendo > Sega > Microsoft). IGDB matches now carry `platforms` and `best_platform`.
- UI: tabs grouped into General (Game list) and Steam (Library and wishlist, Web page with Steam links); Needs attention is a permanent right-hand column; Settings is the cog in the header (`frontend/src/App.tsx`).
- Docs updated: `README.md`, `TASKS.md`, `DECISIONS.md`, `AGENTS.md`.

## Current State
- Working tree clean; everything pushed to `origin/main`.
- Ruff clean, 109 pytest passing, `npm run build` passes.
- The new UI layout was built but not viewed in a browser. Year lookup and ranking are tested with mocked IGDB only, not live.
- The platform is NOT yet set on Backloggd: `BackloggdBrowser` has no platform code and the selector in the log modal is unknown.
- Restart the backend and worker to pick up changes.

## Next Step
- Do a read-only dump of a game's log modal on Backloggd (saved session) to find the platform selector, then add `BackloggdBrowser.set_platform` and call it from the worker with `GameMatch.best_platform`. Afterwards test on the real account with 2-3 games.
- Files: `backend/backloggd.py`, `backend/worker.py`, `scripts/spike_backloggd.py`.
