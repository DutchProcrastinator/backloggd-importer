#!/usr/bin/env bash
# Start the Backloggd importer: backend (127.0.0.1:8787) + worker. Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if [ ! -d frontend/dist ]; then
  echo "Building frontend..."
  (cd frontend && npm install && npm run build)
fi

.venv/bin/python -m backend.app &
BACKEND=$!
.venv/bin/python -m backend.worker &
WORKER=$!
trap 'kill $BACKEND $WORKER 2>/dev/null; wait 2>/dev/null' INT TERM EXIT

echo "Open http://127.0.0.1:8787  (Ctrl+C to stop)"
wait -n $BACKEND $WORKER
