# HANDOFF.md

## Completed
- Phase 0 Playwright spike in `scripts/spike_backloggd.py` (login / dump / set-status).
- Live findings: consent overlay (Google Funding Choices) removed from DOM each visit; analytics banner dismissed with Disagree; status button opens the "Set your played status" modal (`#quick-play-type-modal`, options `div.play-type-option[title]`); active state read from `play_type` (`played` / `completed` / empty).
- Set Played on Grand Theft Auto VI (`play_type` completed -> played), verified by read-only reload.
- Commits 4b5b2f9 .. 49e08a4 pushed to origin/main.

## Current State
- Working tree clean; all commits pushed.
- Spike set-status crashed once after the click while the page reloaded. Fix (wait for domcontentloaded) is committed but not re-run end-to-end.
- Spike only handles Played; Playing/Backlog/Wishlist use a different menu, not implemented.
- Backend, frontend, and pytest are not started.

## Next Step
- Re-run: `.venv/bin/python scripts/spike_backloggd.py set-status --url https://backloggd.com/games/grand-theft-auto-vi/ --status Played` and confirm it exits 0 (Played stays set).
- Then scaffold backend: `scripts/spike_backloggd.py` is the reference; start with `backend/` FastAPI app and `/api/status`.
- Files: `scripts/spike_backloggd.py`, `TASKS.md`, `DECISIONS.md`.
