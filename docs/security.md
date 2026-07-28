# Security and Identity Guide

This guide documents the identity model, least-privilege access, secret handling, network posture, and threat mitigations built into the Async CEA Starter. It is the reference for a security or identity reviewer assessing the kit before production.

## Identity Model

The kit uses three distinct identities, each with a single, well-scoped job. Keeping them separate is deliberate: the channel identity authenticates traffic, the workload identity reaches Azure resources keylessly, and the agent identity provides governance in Microsoft Entra Agent ID and Microsoft Agent 365.

| Identity | Type | Purpose | Secret? |
|----------|------|---------|---------|
| Bot app registration | Microsoft Entra ID application (single-tenant) | Authenticates Azure Bot Service channel traffic to `/api/messages` | Client secret, stored in Azure Key Vault |
| Workload identity | User-assigned managed identity (UAMI) | Lets App Service read Key Vault and Azure Blob Storage **without keys** | None (keyless) |
| Agent identity | Microsoft Entra Agent ID blueprint | Governance and inventory in Microsoft Agent 365 | Managed by the platform |

The bot registration is **single-tenant** (`msaAppType: 'SingleTenant'` in `bot.bicep`), which narrows the token authority to your tenant.

### Optional: Acting as the Signed-In User (On-Behalf-Of)

By default the agent is anonymous — it never handles a user credential. When a workload must act on downstream systems **as the signed-in user**, enable the opt-in On-Behalf-Of (OBO) capability rather than forwarding the bot's client secret. Microsoft Teams single sign-on and Azure Bot Service broker a short-lived, user-scoped, audience-bound token that the backend validates itself; the client secret never leaves the agent. See [User Identity / OBO](user-identity-obo.md) for the design, setup, and a command-line verifier.

## Least-Privilege Access (RBAC)

The workload identity is granted exactly two built-in Azure roles, each scoped to a single resource. It holds no subscription- or resource-group-wide rights.

| Principal | Role | Role definition ID | Scope | Why |
|-----------|------|--------------------|-------|-----|
| UAMI | Storage Blob Data Contributor | `ba92f5b4-2d11-453d-a403-e96b0029c9fe` | The state storage account | Read/write conversation references for proactive delivery |
| UAMI | Key Vault Secrets User | `4633458b-17de-408a-b874-0445c86b69e6` | The Key Vault | Read the bot client secret at runtime |

Key Vault Secrets User is read-only on secret *values* — the identity cannot create, delete, or manage the vault. Storage Blob Data Contributor is scoped to the one account that holds conversation state.

## Secrets Management

- The bot client secret is the **only** application secret. It is stored in Azure Key Vault and consumed by App Service as a Key Vault reference (`keyVaultReferenceIdentity` is the UAMI), so the secret value never appears in app settings, code, or the deployment artifact.
- Key Vault uses **RBAC authorization** (`enableRbacAuthorization: true`), not legacy access policies.
- **Soft delete** is enabled (`enableSoftDelete: true`) so a deleted secret or vault is recoverable.
- Storage **shared-key access is disabled** (`allowSharedKeyAccess: false`) — all access is Microsoft Entra ID / managed-identity based; there are no account keys to leak.

See [operations.md](operations.md#secret-rotation) for the rotation procedure.

## Network Posture (Deviation D1)

The kit keeps the source proof-of-concept's network hardening. Key Vault and Azure Blob Storage are created with `publicNetworkAccess: 'Enabled'` so the deployment can write the secret and provision state, then `scripts/deploy.sh` **locks both down to private endpoints** as its final step:

```bash
az keyvault update -n <vault> --public-network-access Disabled
az storage account update -n <account> -g <rg> --public-network-access Disabled
az webapp restart -n <web-app> -g <rg>   # re-resolve KV reference over the VNet
```

After deploy, App Service reaches Key Vault and Storage over the virtual network via private endpoints (`network.bicep`), with `vnetRouteAllEnabled: true`. The brief public window during provisioning is the accepted **D1** deviation; close it further by pre-creating private endpoints if your policy forbids any public exposure.

## Transport and Data Protection

| Control | Setting | Module |
|---------|---------|--------|
| HTTPS only | `httpsOnly: true` | `hosting.bicep` |
| Minimum TLS (web app) | `minTlsVersion: '1.2'` | `hosting.bicep` |
| Minimum TLS (storage) | `minimumTlsVersion: 'TLS1_2'` | `storage.bicep` |
| FTPS disabled | `ftpsState: 'Disabled'` | `hosting.bicep` |
| No anonymous blob access | `allowBlobPublicAccess: false` | `storage.bicep` |

## Authentication and Authorization Flow

1. Azure Bot Service signs each inbound activity with a bearer token.
2. `jwt_authorization_middleware` (M365 Agents SDK) validates that token on `/api/messages` and returns `401` for any request without a valid `Authorization` header.
3. `/healthz` is intentionally **anonymous**. A small `healthz_middleware` is ordered ahead of the auth middleware and short-circuits `/healthz` with a `200`, so platform health probes (which send no token) do not get a `401`. The health route returns only a static `{"status":"ok"}` — no application data.

## Cross-Cloud Credential Handling

If you swap the stub for a backend hosted on another cloud (see [backend-swap.md](backend-swap.md)), keep credentials out of code:

- **Static API keys** (third-party or cross-cloud endpoints): store the key in Azure Key Vault and surface it to App Service as a Key Vault reference, exactly as the bot secret is handled. The application reads it from an environment variable; the value is never committed.
- **Keyless / federated**: prefer workload identity federation where the target supports OpenID Connect, so no long-lived secret exists. The UAMI pattern in this kit is the Azure-native equivalent; federate it outward rather than minting new keys.
- Never place a secret in `infra/main.bicepparam`, app settings inline values, or source.

## Threat Model

| Threat | Mitigation in the kit |
|--------|------------------------|
| Spoofed inbound requests to `/api/messages` | Bot-channel JWT validation; anonymous requests rejected with `401` |
| Leaked storage account key | No keys exist — `allowSharedKeyAccess: false`, managed-identity access only |
| Secret exposure in code or settings | Key Vault reference; secret never in artifact, settings, or source; scrub gate in CI |
| Over-privileged workload identity | Exactly two scoped built-in roles; no wildcard or RG-wide grants |
| Data exfiltration over public network | Private endpoints; public network access disabled post-deploy (D1) |
| Downgraded transport | TLS 1.2 minimum and HTTPS-only enforced on web app and storage |
| Health endpoint as an information leak | `/healthz` returns a static status only; no data, no auth bypass for other routes |

## Next Steps

1. Enable Microsoft Defender for Cloud on the subscription to continuously assess the App Service, Key Vault, and storage account posture.
2. Forward App Service and Key Vault diagnostic logs to a Log Analytics workspace (and Microsoft Sentinel, if in use) for auditing.
3. If policy forbids any public exposure, pre-create private endpoints so Key Vault and Storage are never publicly reachable, even transiently.
4. Register the agent identity in Microsoft Agent 365 per the [Agent 365 runbook](agent-365-runbook.md) for governance and inventory.
