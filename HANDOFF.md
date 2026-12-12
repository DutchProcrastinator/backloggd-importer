# HANDOFF.md

## Completed
- Project continuity docs, GPL-3.0 `LICENSE`, initial Git commit.
- Phase 0 Playwright spike script `scripts/spike_backloggd.py` (login / dump / set-status). Lint passes; not yet run against Backloggd.
- Local venv at `.venv` with playwright, ruff, pytest; Chromium installed.

## Current State
- Selectors and login URL in the spike are unverified placeholders.
- The blueprint file `backloggd-importer-blueprint.md` was lost; its content is summarized in `DECISIONS.md` and `README.md`.

## Next Step
- Run `.venv/bin/python scripts/spike_backloggd.py login` (headful; log in by hand).
- Run `dump --url <game page>` and update the selector constants in `scripts/spike_backloggd.py`.
- Then `set-status --url <game page> --status Played`. Record results in `DECISIONS.md`.
