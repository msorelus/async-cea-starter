# Troubleshooting

Common issues and their solutions.

## Bot Returns HTTP 401

**Symptom:** `curl https://<app>/api/messages` returns `401 Unauthorized`.

**This is expected.** The bot framework middleware (`jwt_authorization_middleware`) rejects unauthenticated requests.  A 401 response confirms the app is running and the auth middleware is active.

## Bot Returns HTTP 405

**Symptom:** A GET request to `/api/messages` returns `405 Method Not Allowed`.

**This is expected.** The endpoint only accepts POST requests from the Azure Bot Service connector.

## Proactive Delivery Fails

**Symptom:** The ack message arrives but the final answer never appears.

Possible causes:

1. **`alwaysOn` is not set** — if the App Service idles and unloads the process, in-flight `asyncio` tasks are killed.  Verify `alwaysOn: true` in hosting.bicep.
2. **Storage misconfiguration** — if using `BlobStorage`, check that `AZURE_STORAGE_BLOB_ENDPOINT` and `AZURE_CLIENT_ID` are set correctly, and that the managed identity has the `Storage Blob Data Contributor` role.
3. **Network lockdown** — after disabling public access, the web app must be restarted so Key Vault references resolve over the private endpoint.  See [manual steps](manual-steps.md#3-network-lockdown-sequence-d1).

## BlobStorage Round-Trip Verification (S1)

If you suspect the durable proactive store is not working, run this probe from a Python environment with the `microsoft-agents-storage-blob` package installed and valid Azure credentials:

```python
import asyncio
from azure.identity.aio import ManagedIdentityCredential
from microsoft_agents.storage.blob import BlobStorage, BlobStorageConfig
from microsoft_agents.hosting.core import Conversation

async def probe():
    credential = ManagedIdentityCredential(client_id="<your-uami-client-id>")
    config = BlobStorageConfig(
        url="https://<your-storage>.blob.core.windows.net/",
        credential=credential,
        container_name="bot-state",
    )
    store = BlobStorage(config)

    key = "probe-test-key"
    conv = Conversation()
    await store.write({key: conv})
    result = await store.read([key], target_cls=Conversation)
    assert key in result, f"Key {key} not found in store"
    print("BlobStorage round-trip: OK")
    await credential.close()

asyncio.run(probe())
```

This probe validates that managed-identity authentication, blob writes, and blob reads all work end-to-end.

## M365 Copilot Surface Not Working

1. Verify the `M365Extensions` channel is enabled:

   ```bash
   az rest --method GET \
     --url "https://management.azure.com/subscriptions/<sub>/resourceGroups/<rg>/providers/Microsoft.BotService/botServices/<bot>/channels/M365Extensions?api-version=2022-09-15"
   ```

2. Verify the manifest includes `copilotAgents.customEngineAgents`:

   ```bash
   cat appPackage/manifest.json | python3 -c "import sys,json; m=json.load(sys.stdin); print(m.get('copilotAgents',{}).get('customEngineAgents','MISSING'))"
   ```

3. The Teams app package must be re-uploaded after any manifest changes.

## Post-Deploy Smoke Test (S2)

After deploying to Azure App Service, confirm the app is running:

```bash
curl -s -o /dev/null -w "%{http_code}" https://<your-webapp>.azurewebsites.net/api/messages
# Expected: 401 (auth middleware active, app is running)
```

A `200` or `5xx` response indicates a problem — check the App Service logs.

## App Service Logs

```bash
az webapp log tail --resource-group <rg> --name <webapp-name>
```

## Next Steps

- Review the [architecture](architecture.md) for the full async/proactive flow
- See [backend swap](backend-swap.md) to replace the stub with your real agent
