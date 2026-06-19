# Manual Steps

Steps that must be performed manually after the automated deployment (`scripts/deploy.sh`) completes.

## 1. Upload the Teams App Package

The deployment script produces `appPackage/async-cea-starter.zip`.  Upload it to your tenant:

1. Open the **Microsoft Teams Admin Center** → **Teams apps** → **Manage apps**
2. Click **Upload new app** → **Upload** → select `appPackage/async-cea-starter.zip`
3. Once uploaded, the app appears in the **Manage apps** list.  Approve / publish it as needed for your tenant's app policy.
4. Users can then find "Async CEA Starter" in the Teams app catalog and install it for 1:1 chat.

## 2. Enable the M365Extensions Channel (Verification)

The Bicep template provisions the `M365Extensions` channel automatically alongside the `MsTeamsChannel`.  After deployment, verify it is active:

```bash
az rest --method GET \
  --url "https://management.azure.com/subscriptions/<sub-id>/resourceGroups/<rg>/providers/Microsoft.BotService/botServices/<bot-name>/channels/M365Extensions?api-version=2022-09-15"
```

If the channel does not appear (e.g., the region or SKU did not support it at deploy time), enable it manually:

```bash
az rest --method PUT \
  --url "https://management.azure.com/subscriptions/<sub-id>/resourceGroups/<rg>/providers/Microsoft.BotService/botServices/<bot-name>/channels/M365Extensions?api-version=2022-09-15" \
  --body '{"location":"global","properties":{"channelName":"M365Extensions","properties":{}}}'
```

## 3. Network Lockdown Sequence (D1)

The deployment script already handles the post-deploy lockdown, but if you need to repeat it manually:

1. **Seed the Key Vault secret** — this happens during `az deployment group create` while KV public access is still enabled.
2. **Disable public access on Key Vault:**

   ```bash
   az keyvault update -n <kv-name> --public-network-access Disabled
   ```

3. **Disable public access on Storage:**

   ```bash
   az storage account update -n <storage-name> -g <rg> --public-network-access Disabled
   ```

4. **Restart the web app** so it re-resolves the Key Vault reference over the private endpoint:

   ```bash
   az webapp restart --resource-group <rg> --name <webapp-name>
   ```

After this sequence, the bot reaches Key Vault and Blob Storage exclusively over the VNet via private endpoints.

## 4. Register the Entra Agent ID

Follow the [Agent 365 Registration Runbook](agent-365-runbook.md) to mint an Entra Agent ID and register the agent in Agent 365.

## Next Steps

- Verify the [end-state checklist](../README.md#end-state-checklist)
- Send a test message in both Teams and M365 Copilot
