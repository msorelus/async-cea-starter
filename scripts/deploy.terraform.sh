#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Deploy the Async CEA Starter with Terraform.
#
# Prerequisites:
#   - az login (done)
#   - Resource group already created
#   - Directory permission to create an Entra app (or pass BOT_APP_ID/BOT_APP_SECRET)
#
# Usage:
#   WORKLOAD_NAME=cea OWNER=<owner> RG=<resource-group> ./scripts/deploy.terraform.sh
#   BOT_APP_ID=<appId> BOT_APP_SECRET=<secret> WORKLOAD_NAME=cea OWNER=<owner> RG=<resource-group> ./scripts/deploy.terraform.sh
# ---------------------------------------------------------------------------
set -euo pipefail

RG="${RG:?Set RG to your resource group name}"
WORKLOAD_NAME="${WORKLOAD_NAME:?Set WORKLOAD_NAME to the short workload token, e.g. cea}"
OWNER="${OWNER:?Set OWNER to the resource owner tag value}"
ENTRA_APP_NAME="${ENTRA_APP_NAME:-async-cea-starter-bot}"
ENVIRONMENT="${ENVIRONMENT:-dev}"
LOCATION_CODE="${LOCATION_CODE:-eus2}"
COST_CENTER="${COST_CENTER:-engineering}"
APPLICATION_NAME="${APPLICATION_NAME:-async-cea-starter}"
APP_SERVICE_SKU_NAME="${APP_SERVICE_SKU_NAME:-B1}"
STATE_CONTAINER_NAME="${STATE_CONTAINER_NAME:-bot-state}"
BOT_DISPLAY_NAME="${BOT_DISPLAY_NAME:-Async CEA Starter}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ARTIFACT_DIR="$ROOT/.azure/terraform-deploy"
ZIP="$ARTIFACT_DIR/app.zip"

mkdir -p "$ARTIFACT_DIR"

cleanup_artifact() {
  rm -f "$ZIP"
}
trap cleanup_artifact EXIT

echo "==> Context"
az account show --query "{subscription:name, user:user.name}" -o table
SUBSCRIPTION_ID="$(az account show --query id -o tsv)"
TENANT_ID="$(az account show --query tenantId -o tsv)"
LOCATION="${LOCATION:-$(az group show --name "$RG" --query location -o tsv)}"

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
      cat >&2 <<MSG

ERROR: could not create the Entra app (insufficient directory permissions).
Create it manually (see docs/manual-steps.md), then re-run:
  BOT_APP_ID=<appId> BOT_APP_SECRET=<secret> WORKLOAD_NAME=$WORKLOAD_NAME OWNER=$OWNER RG=$RG ./scripts/deploy.terraform.sh
MSG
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
# 2. Deploy infrastructure (Terraform)
# ---------------------------------------------------------------------------
echo "==> Initializing Terraform"
terraform -chdir="$ROOT/infra/terraform" init

echo "==> Applying Terraform infrastructure"
terraform -chdir="$ROOT/infra/terraform" apply -auto-approve \
  -var="subscription_id=$SUBSCRIPTION_ID" \
  -var="resource_group_name=$RG" \
  -var="tenant_id=$TENANT_ID" \
  -var="workload_name=$WORKLOAD_NAME" \
  -var="environment=$ENVIRONMENT" \
  -var="location=$LOCATION" \
  -var="location_code=$LOCATION_CODE" \
  -var="owner=$OWNER" \
  -var="cost_center=$COST_CENTER" \
  -var="application_name=$APPLICATION_NAME" \
  -var="bot_app_id=$BOT_APP_ID" \
  -var="bot_app_tenant_id=$TENANT_ID" \
  -var="app_service_sku_name=$APP_SERVICE_SKU_NAME" \
  -var="state_container_name=$STATE_CONTAINER_NAME" \
  -var="bot_display_name=$BOT_DISPLAY_NAME"

WEBAPP="$(terraform -chdir="$ROOT/infra/terraform" output -raw webAppName)"
MSG_ENDPOINT="$(terraform -chdir="$ROOT/infra/terraform" output -raw botMessagingEndpoint)"
STORAGE_BLOB="$(terraform -chdir="$ROOT/infra/terraform" output -raw storageBlobEndpoint)"
STORAGE_NAME="$(terraform -chdir="$ROOT/infra/terraform" output -raw storageAccountName)"
KEYVAULT_NAME="$(terraform -chdir="$ROOT/infra/terraform" output -raw keyVaultName)"
echo "    webApp=$WEBAPP"
echo "    messagingEndpoint=$MSG_ENDPOINT"

# ---------------------------------------------------------------------------
# 3. Seed BotAppSecret into Key Vault (D1 brief public window)
# ---------------------------------------------------------------------------
# SP1: validate live whether this public window can be removed by writing the
# secret while Key Vault public network access remains disabled.
echo "==> Seeding BotAppSecret into Key Vault"
az keyvault update --name "$KEYVAULT_NAME" --resource-group "$RG" --public-network-access Enabled --only-show-errors >/dev/null
az keyvault secret set --name BotAppSecret --value "$BOT_APP_SECRET" --vault-name "$KEYVAULT_NAME" --only-show-errors >/dev/null
az keyvault update --name "$KEYVAULT_NAME" --resource-group "$RG" --public-network-access Disabled --only-show-errors >/dev/null
echo "==> Restarting web app to re-resolve Key Vault reference over the VNet"
az webapp restart --resource-group "$RG" --name "$WEBAPP" --only-show-errors >/dev/null

# ---------------------------------------------------------------------------
# 4. Package and deploy the Python CEA
# ---------------------------------------------------------------------------
echo "==> Packaging Python app"
rm -f "$ZIP"
( cd "$ROOT/python" && zip -q -r -y "$ZIP" \
    app.py agent.py backends.py async_reply.py config.py obs.py requirements.txt \
    -x '*/__pycache__/*' '*/.DS_Store' )
echo "    artifact: $(du -h "$ZIP" | cut -f1)"

echo "==> Zip-deploying to $WEBAPP"
az webapp deploy --resource-group "$RG" --name "$WEBAPP" --src-path "$ZIP" --type zip --only-show-errors >/dev/null
echo "    deployed."

# ---------------------------------------------------------------------------
# 5. Build the Teams app package
# ---------------------------------------------------------------------------
echo "==> Building Teams app package"
"$ROOT/scripts/package-teams.sh" "$BOT_APP_ID"

# ---------------------------------------------------------------------------
# 6. Restart the web app
# ---------------------------------------------------------------------------
echo "==> Restarting web app"
az webapp restart --resource-group "$RG" --name "$WEBAPP" --only-show-errors >/dev/null

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
cat <<SUMMARY

================================================================================
 DEPLOY COMPLETE
--------------------------------------------------------------------------------
 Bot Entra app id  : $BOT_APP_ID
 Web App           : $WEBAPP
 Messaging endpoint: $MSG_ENDPOINT
 State blob        : $STORAGE_BLOB
 Storage account   : $STORAGE_NAME
 Teams package     : appPackage/async-cea-starter.zip

 NEXT (manual): see docs/manual-steps.md
   1. Upload the Teams package — Teams Admin Center > Manage apps > Upload
   2. Register the Entra Agent ID — see docs/agent-365-runbook.md
================================================================================
SUMMARY
