# Operations Guide

This guide covers running the Async CEA Starter in production: what to monitor, how it behaves on restart, how it scales, and how to rotate secrets and roll back. It is written for the engineer who owns the deployed agent day to day.

## Health and Monitoring

### Liveness probe

The app exposes an unauthenticated `GET /healthz` endpoint that returns `200 {"status":"ok"}`. It is wired to App Service via `healthCheckPath: '/healthz'` in `infra/modules/hosting.bicep`, so the platform removes an unhealthy instance from rotation automatically.

The probe deliberately bypasses the bot-channel JWT auth middleware (it is ordered ahead of it in `app.py`). Health pings carry no `Authorization` header, and the bot-channel middleware returns `401` for anonymous requests — so a probe routed through that middleware would mark every instance unhealthy.

### Signals to watch

| Signal | Where | Healthy looks like |
|--------|-------|--------------------|
| Health check status | App Service → Health check | All instances healthy |
| HTTP 5xx rate | App Service → Metrics | Near zero |
| Response time on `/api/messages` | App Service → Metrics | Ack returns in well under 15 s |
| App restarts / recycles | App Service → Diagnose and solve problems | Infrequent, expected only on deploy/scale |
| Worker errors | Log stream (`[async] worker failed …`) | None under normal load |

### Logs

Stream logs with the Azure CLI:

```bash
az webapp log tail --name <web-app-name> --resource-group <resource-group>
```

The async pattern emits structured `print` lines (`[async] stored conversation …`, `[async] backend done after … ms`) that trace each turn end to end.

### Optional telemetry

`python/obs.py` is a no-op observability seam. Set `OBS_HUB_URL` (App Service setting) to fire-and-forget stage events (`ack.sent`, `worker.start`, `proactive.delivered`) to your own sink. For production telemetry we recommend wiring Azure Monitor Application Insights into the App Service and, optionally, forwarding `obs.py` events there.

## Scaling and Availability

This is the most important operational characteristic of the kit, and the one to understand before production.

### Reference posture: single process

The long-running job runs **in-process** on a detached `asyncio` task (`asyncio.create_task` in `async_reply.py`). Azure Blob Storage makes the proactive *delivery* durable — the conversation reference survives a restart — but the in-flight *compute* does not. If the App Service instance recycles while a worker is mid-flight, that job is lost and the user receives no final answer for that turn.

This is an intentional trade-off that keeps the starter to a single process with no external worker dependency. It is appropriate for a reference deployment, a pilot, or low-to-moderate concurrent volume on a single always-on instance.

| Concern | Reference posture (as shipped) | Production-grade path |
|---------|-------------------------------|------------------------|
| Where the long job runs | In-process `asyncio` task | Dedicated durable worker |
| Survives instance recycle | Delivery yes; in-flight compute no | Yes, end to end |
| Horizontal scale-out | Limited — each instance owns its own tasks | Natural — workers pull from a queue |
| Back-pressure / retries | None | Queue-native (visibility timeout, dead-letter) |

### Production-grade path: offload to a durable worker

For production, decouple acknowledgement from computation. The message handler still acks fast and stores the conversation reference, but instead of spawning an in-process task it enqueues a job. A separate worker tier processes the queue and delivers the answer proactively using the stored reference.

```text
                 ack (<15s)
  Teams / M365 ────────────────► App Service (/api/messages)
   Copilot                          │  1. ack
       ▲                            │  2. store ConversationReference (Blob)
       │                            │  3. enqueue job  ──────────────┐
       │                                                             ▼
       │                                              Azure Storage Queue
       │                                              or Azure Service Bus
       │                                                             │
       │                                                             ▼
       │                                          Durable worker (Azure Functions
       │                                          or Azure Container Apps job)
       │  proactive final answer                                     │
       └───────────────────────────  continue_conversation  ◄───────┘
                                       (reads stored reference)
```

Because the proactive delivery already flows through the stored `ConversationReference`, only the middle step changes — the Teams/Microsoft 365 Copilot surfaces and the delivery code stay identical. This is the same seam discipline the backend swap uses.

## Restart and Recycle Behavior

| Event | Effect | Mitigation |
|-------|--------|------------|
| Deploy (zip push) | App restarts; in-flight workers lost | Deploy during low traffic; adopt durable worker for zero-loss |
| Platform recycle / scale | Same as above | `alwaysOn: true` is set; minimize recycles |
| Key Vault reference re-resolve | Brief restart after network lockdown | Expected once during `deploy.sh` |
| Blob Storage unreachable | App falls back to `MemoryStorage` (non-durable) | Alert on the `[app] BlobStorage init failed` log line |

## Secret Rotation

The only application secret is the bot's client secret, stored in Azure Key Vault and consumed by App Service as a Key Vault reference.

1. Create a new client secret on the bot's Microsoft Entra ID app registration.
2. Update the Key Vault secret to the new value.
3. Restart the web app so it re-resolves the reference:

   ```bash
   az webapp restart --name <web-app-name> --resource-group <resource-group>
   ```

4. Confirm a Teams turn still acks and delivers, then remove the old secret from Microsoft Entra ID.

Key Vault uses RBAC authorization; the web app's user-assigned managed identity holds only **Key Vault Secrets User**, so it can read the secret but cannot manage the vault.

## Deploy and Rollback

- **Deploy:** `RG=<resource-group> ./scripts/deploy.sh` (idempotent — reuses the existing app registration and infrastructure).
- **Roll back code:** redeploy the previous commit's `python/` zip, or use App Service deployment slots if you have added them.
- **Roll back infrastructure:** Bicep is declarative — re-deploy a known-good `main.bicep` / `main.bicepparam` pair.

## Backup and State

Conversation state lives in the Azure Blob Storage container (`bot-state` by default). It holds conversation references for proactive delivery, not business data. Enable blob soft delete and point-in-time restore on the storage account if you need recovery guarantees.

## Cost

The reference footprint is small: one App Service (Linux, always-on), one storage account, one Key Vault, one Azure Bot registration, plus VNet and private endpoints. The Teams and Microsoft 365 Copilot channels themselves carry no Azure Bot Service meter. The largest line item is typically the App Service plan.

> *Cost estimates are provided for planning purposes based on publicly available Azure pricing. Actual costs may vary based on usage, region, and applicable discounts (EA, CSP, reservations). Validate estimates using the [Azure Pricing Calculator](https://azure.microsoft.com/pricing/calculator/).*

## Next Steps

1. Wire Azure Monitor Application Insights into the App Service for request, dependency, and exception telemetry.
2. Add alerts on health-check failures, the 5xx rate, and the `BlobStorage init failed` log line.
3. For production volume, adopt the durable-worker path above so no in-flight job is lost on recycle.
4. Add an App Service deployment slot to make code rollback instant.
