#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Deploy the Async CEA Starter to Azure.
#
# Prerequisites:
#   - az login (done)
#   - Resource group already created
#   - Directory permission to create an Entra app (or pass BOT_APP_ID/BOT_APP_SECRET)
#
# Usage:
#   ./scripts/deploy.sh
#   BOT_APP_ID=<appId> BOT_APP_SECRET=<secret> ./scripts/deploy.sh
# ---------------------------------------------------------------------------
set -euo pipefail

RG="${RG:?Set RG to your resource group name}"
ENTRA_APP_NAME="${ENTRA_APP_NAME:-async-cea-starter-bot}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "==> Context"
az account show --query "{subscription:name, user:user.name}" -o table
TENANT_ID="$(az account show --query tenantId -o tsv)"
SIGNED_IN_OID="$(az ad signed-in-user show --query id -o tsv 2>/dev/null || true)"

# ---------------------------------------------------------------------------
# 1. Bot Entra app registration (SingleTenant) + client secret
# ---------------------------------------------------------------------------
if [[ -n "${BOT_APP_ID:-}" && -n "${BOT_APP_SECRET:-}" ]]; then
  echo "==> Using provided BOT_APP_ID (skipping app creation)"
else
  echo "==> Ensuring Entra app '$ENTRA_APP_NAME'"
  BOT_APP_ID="$(az ad app list --display-name "$ENTRA_APP_NAME" --query "[0].appId" -o tsv 2>/dev/null || true)"
  if [[ -z "$BOT_APP_ID" ]]; then
    if ! BOT_APP_ID="$(az ad app create --display-name "$ENTRA_APP_NAME" --sign-in-audience AzureADMyOrg --query appId -o tsv 2>/dev/null)"; then
      cat >&2 <<EOF

ERROR: could not create the Entra app (insufficient directory permissions).
Create it manually (see docs/manual-steps.md), then re-run:
  BOT_APP_ID=<appId> BOT_APP_SECRET=<secret> ./scripts/deploy.sh
EOF
      exit 1
    fi
    echo "    created appId=$BOT_APP_ID"
  else
    echo "    found existing appId=$BOT_APP_ID"
  fi
  echo "==> Resetting client secret"
  BOT_APP_SECRET="$(az ad app credential reset --id "$BOT_APP_ID" --display-name bot-secret --years 1 --query password -o tsv)"
fi

# Bot Service requires a service principal for the app.
az ad sp show --id "$BOT_APP_ID" >/dev/null 2>&1 || az ad sp create --id "$BOT_APP_ID" >/dev/null 2>&1 || true

# ---------------------------------------------------------------------------
# 2. Deploy infrastructure (Bicep)
# ---------------------------------------------------------------------------
echo "==> Deploying infrastructure"
DEPLOY_JSON="$(az deployment group create \
  --resource-group "$RG" \
  --name "async-cea-$(date +%Y%m%d%H%M%S)" \
  --template-file "$ROOT/infra/main.bicep" \
  --parameters "$ROOT/infra/main.bicepparam" \
  --parameters botAppId="$BOT_APP_ID" botAppSecret="$BOT_APP_SECRET" botAppTenantId="$TENANT_ID" \
  --query properties.outputs -o json)"

get() { echo "$DEPLOY_JSON" | jq -r ".$1.value"; }
WEBAPP="$(get webAppName)"
MSG_ENDPOINT="$(get botMessagingEndpoint)"
STORAGE_BLOB="$(get storageBlobEndpoint)"
STORAGE_NAME="$(get storageAccountName)"
KEYVAULT_NAME="$(get keyVaultName)"
echo "    webApp=$WEBAPP"
echo "    messagingEndpoint=$MSG_ENDPOINT"

# ---------------------------------------------------------------------------
# 3. Package and deploy the Python CEA
# ---------------------------------------------------------------------------
echo "==> Packaging Python app"
ZIP="$(mktemp -d)/app.zip"
( cd "$ROOT/python" && zip -q -r -y "$ZIP" \
    app.py agent.py backends.py async_reply.py config.py obs.py requirements.txt \
    -x '*/__pycache__/*' '*/.DS_Store' )
echo "    artifact: $(du -h "$ZIP" | cut -f1)"

echo "==> Zip-deploying to $WEBAPP"
az webapp deploy --resource-group "$RG" --name "$WEBAPP" --src-path "$ZIP" --type zip --only-show-errors >/dev/null
echo "    deployed."

# ---------------------------------------------------------------------------
# 4. Build the Teams app package
# ---------------------------------------------------------------------------
echo "==> Building Teams app package"
"$ROOT/scripts/package-teams.sh" "$BOT_APP_ID"

# ---------------------------------------------------------------------------
# 5. Lock down PaaS dependencies to private endpoints (D1 network hardening)
# ---------------------------------------------------------------------------
echo "==> Locking down Key Vault + Storage to private endpoints"
az keyvault update -n "$KEYVAULT_NAME" --public-network-access Disabled --only-show-errors >/dev/null
az storage account update -n "$STORAGE_NAME" -g "$RG" --public-network-access Disabled --only-show-errors >/dev/null
echo "    public network access disabled on $KEYVAULT_NAME and $STORAGE_NAME"
echo "==> Restarting web app to re-resolve Key Vault reference over the VNet"
az webapp restart --resource-group "$RG" --name "$WEBAPP" --only-show-errors >/dev/null

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
cat <<EOF

================================================================================
 DEPLOY COMPLETE
--------------------------------------------------------------------------------
 Bot Entra app id  : $BOT_APP_ID
 Web App           : $WEBAPP
 Messaging endpoint: $MSG_ENDPOINT
 State blob        : $STORAGE_BLOB
 Teams package     : appPackage/async-cea-starter.zip

 NEXT (manual): see docs/manual-steps.md
   1. Upload the Teams package — Teams Admin Center > Manage apps > Upload
   2. Register the Entra Agent ID — see docs/agent-365-runbook.md
================================================================================
EOF
