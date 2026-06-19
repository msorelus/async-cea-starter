#!/usr/bin/env bash
# Builds the Teams app package (manifest + icons) with the bot's Entra app id
# injected, producing appPackage/async-cea-starter.zip ready for upload.
#
# Usage: scripts/package-teams.sh <bot-app-id>
set -euo pipefail

BOT_APP_ID="${1:-}"
if [[ -z "$BOT_APP_ID" ]]; then
  echo "usage: $0 <bot-app-id>" >&2
  exit 1
fi

DIR="$(cd "$(dirname "$0")/.." && pwd)/appPackage"
OUT="$DIR/async-cea-starter.zip"
TMP="$(mktemp -d)"
trap 'trash "$TMP" 2>/dev/null || true' EXIT

sed "s/__BOT_APP_ID__/$BOT_APP_ID/g" "$DIR/manifest.json" > "$TMP/manifest.json"
cp "$DIR/color.png" "$DIR/outline.png" "$TMP/"

[ -f "$OUT" ] && trash "$OUT" 2>/dev/null || true
( cd "$TMP" && zip -q -r "$OUT" manifest.json color.png outline.png )
echo "Wrote $OUT (botId=$BOT_APP_ID)"
