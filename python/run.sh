#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Run the Async CEA Starter locally.
#
# Bot channel creds are loaded from the file pointed to by $ENV_FILE (defaults
# to ../.env).  Override individual vars on the command line:
#
#   STUB_DELAY_SECONDS=60 ./run.sh        # 60 s hold
#   ASYNC_MODE=false ./run.sh             # synchronous fallback
# ---------------------------------------------------------------------------
set -euo pipefail
cd "$(dirname "$0")"

# --- Load environment from .env (if present) ---
ENV_FILE="${ENV_FILE:-../.env}"
if [ -f "$ENV_FILE" ]; then
  set -a; . "$ENV_FILE"; set +a
fi

# --- Defaults ---
export PORT="${PORT:-3978}"
export ASYNC_MODE="${ASYNC_MODE:-true}"
export STUB_DELAY_SECONDS="${STUB_DELAY_SECONDS:-30}"

export PYTHONUNBUFFERED=1
exec python -u app.py
