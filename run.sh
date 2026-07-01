#!/usr/bin/env bash
# Launch the WebCoder backend (serves the API + the static frontend).
set -euo pipefail
cd "$(dirname "$0")"
# backend = the webcoder package; "." = repo root (for plugins listed in WC_PLUGINS).
export PYTHONPATH="backend:.:${PYTHONPATH:-}"
HOST="${WC_HOST:-0.0.0.0}"
PORT="${WC_PORT:-8000}"
# --reload watches *.py; also watch *.yaml/*.md so template & skill edits reload.
exec uvicorn webcoder.main:app --reload \
  --reload-include "*.py" --reload-include "*.yaml" --reload-include "*.md" \
  --host "$HOST" --port "$PORT"
