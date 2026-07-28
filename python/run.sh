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

# --- User identity / On-Behalf-Of (OFF by default; the async POC is unchanged) ---
# Enable with:  OBO_ENABLED=true ./run.sh
# Requires a "GRAPH" Azure Bot OAuth connection + Expose-an-API on the bot's Entra
# app (api://botid-<botAppId>, access_as_user) and webApplicationInfo in the Teams
# manifest. To also forward a real OBO bearer to your backend, register the backend
# API, add a second Azure Bot OAuth connection, and set BACKEND_OAUTH_CONNECTION +
# BACKEND_API_SCOPE. Full walkthrough: docs/user-identity-obo.md.
export OBO_ENABLED="${OBO_ENABLED:-false}"
export GRAPH_OAUTH_CONNECTION="${GRAPH_OAUTH_CONNECTION:-GRAPH}"
export GRAPH_SCOPES="${GRAPH_SCOPES:-User.Read}"
export BACKEND_OAUTH_CONNECTION="${BACKEND_OAUTH_CONNECTION:-}"
export BACKEND_API_SCOPE="${BACKEND_API_SCOPE:-}"

export PYTHONUNBUFFERED=1
exec python -u app.py
