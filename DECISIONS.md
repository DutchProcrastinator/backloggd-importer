# DECISIONS.md — Architecture Decision Log

- [2026-12-12] Stack: Python 3.11+ FastAPI backend with SQLite queue, React + Vite + TypeScript + Tailwind frontend — matches the blueprint and keeps the queue local and simple.
- [2026-12-12] Playwright spike before Steam/IGDB work — Backloggd has no API, so the browser automation is the main project risk.
- [2026-12-12] Match via IGDB only; use IGDB's external-games lookup for Steam app IDs — IGDB provides the slug needed for the Backloggd URL, so the Steam Store search step is redundant.
- [2026-12-12] One Playwright worker drains the queue — avoids concurrent browser sessions against Backloggd.
