#!/usr/bin/env bash
#
# scrub gate — fail if any live, customer, or environment-specific identifier
# leaked back into the kit.  Run locally and in CI before every commit.
#
#   bash scripts/scrub_gate.sh
#
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# Markers that must NEVER appear in a sanitized kit.  Placeholders such as
# __BOT_APP_ID__ and <Your Organization> are intentional and are NOT listed.
PATTERNS='aurelius-dev|devtunnels\.ms|7a301403|\.copilot/session-state|maxorelus|Marriott|FOUNDRY_|MODEL_DEPLOYMENT_NAME|AIProjectClient|Aurelius Dev'

hits="$(grep -rIEn "$PATTERNS" "$ROOT" \
  --exclude-dir=.git \
  --exclude-dir=.venv \
  --exclude-dir=__pycache__ \
  --exclude-dir=node_modules \
  --exclude=scrub_gate.sh 2>/dev/null || true)"

if [ -n "$hits" ]; then
  echo "scrub gate FAILED — live/customer identifiers found:"
  echo "$hits"
  exit 1
fi

echo "scrub gate OK — no live identifiers"
