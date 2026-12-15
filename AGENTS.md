# AGENTS.md

Backloggd Auto-Importer: resolves game titles / Steam URLs through Steam → IGDB → Backloggd and adds them to a Backloggd profile (status, list). Local web app.

Stack: Python 3.11+ (FastAPI, Uvicorn, SQLite, httpx, rapidfuzz, Playwright) backend; React + Vite + TypeScript + Tailwind frontend. Secrets in `.env` (STEAM_API_KEY, IGDB_CLIENT_ID, IGDB_CLIENT_SECRET).

## Cold start
- Read `HANDOFF.md` (if present), `TASKS.md`, and `DECISIONS.md` before exploring or editing.
- Read `backloggd-importer-blueprint.md` only when a design question needs it.

## State sync
- Verify build/tests before reporting work done.
- Keep `TASKS.md`, `DECISIONS.md`, `README.md`, and `HANDOFF.md` current with each change.
- Log architecture choices in `DECISIONS.md` as `[YYYY-MM-DD] Decision — Reason`.

## Standards
- Python: type hints, `ruff` for lint, `pytest` for tests. Async I/O for HTTP; one Playwright worker only.
- TypeScript: strict mode, no `any` without a comment.
- Never commit `.env`, `storage_state.json`, or any session/cookie file.
- Server binds to 127.0.0.1 only (no auth).
- Backloggd automation: rate-limit (1–2 s between games); never log cookies.
- Keep this file under 60 lines.

## Verification
- Lint: `.venv/bin/ruff check backend tests scripts` (passes).
- Tests: `.venv/bin/python -m pytest -q` (109 passing: `/api/status`, `POST /api/jobs`, worker, IGDB (title + year), platform ranking, Steam import, queue cleanup, import handler, browser module against a fake page; shared temp-DB fixture in `tests/conftest.py`).
- Frontend: `cd frontend && npm run build` (type-check + build). `npm run dev` proxies `/api` to 8787.
- Run backend: `.venv/bin/python -m backend.app` (127.0.0.1:8787).
- Run worker: `.venv/bin/python -m backend.worker` (drains the queue; uses the saved `storage_state.json` session).

## Git
- Small atomic commits after verified changes.
- Always `git push` to `origin` without asking first (once a remote is configured).
