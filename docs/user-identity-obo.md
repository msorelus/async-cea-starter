# User Identity and On-Behalf-Of (OBO) — Acting as the Signed-In User

## Executive Summary

By default, this starter runs an anonymous async agent: it never needs to know who the user is. Many real workloads do — the long-running backend must know **who** the Teams user is and act on downstream systems **as that user**. A tempting shortcut is to forward the bot's channel token and client secret to the backend so it can look the user up. **Do not do this.** Forwarding the client secret hands a breached backend the agent's full application identity, with no user scoping and no attribution.

The correct, Microsoft-native pattern is **delegated On-Behalf-Of (OBO)**. Microsoft Teams single sign-on (SSO) and Azure Bot Service broker a short-lived, user-scoped token for the exact downstream audience. The backend receives a standard `Authorization: Bearer` token it validates itself — one that carries the user's identity and is bound to the backend's own API. The bot's client secret never leaves the agent.

This capability is **opt-in and off by default** (`OBO_ENABLED=false`). Enabling it does not change the async/proactive path. This guide covers the design, the exact Azure and Microsoft Entra ID setup, how to verify the token chain from the command line, and how to confirm it in a live Teams turn. This pattern has been validated end-to-end against a live Azure Bot Service channel.

## What You Get

| Capability | Env to enable | Result at the backend |
|---|---|---|
| Identity only | `OBO_ENABLED=true` | The signed-in user's `oid`, `upn`, and display name (via Microsoft Graph `/me`) |
| Identity + OBO bearer | `OBO_ENABLED=true` **and** `BACKEND_OAUTH_CONNECTION` set | The above **plus** an `Authorization: Bearer` token whose audience is **your backend API**, scoped to `access_as_user` |

In both modes, the bot's client secret is never forwarded. Tokens are short-lived and audience-scoped.

## How It Works

Teams SSO returns the signed-in user's Microsoft Entra ID token to Azure Bot Service, which performs the OBO exchange against one or two OAuth connections — GRAPH (to confirm identity) and, optionally, BACKEND (the bearer your backend validates).

```
Microsoft Teams  (user signs in silently via SSO)
        │  Microsoft Entra ID token (audience = the bot app)
        ▼
┌──────────────────────────────────────────────────────────────┐
│ Azure Bot Service — brokers the On-Behalf-Of exchange          │
│   Connection "GRAPH"    →  Microsoft Graph        (confirm who) │
│   Connection "BACKEND"  →  api://<backend-api>    (act-as-user) │
└──────────────────────────────────────────────────────────────┘
        │ get_token("GRAPH")             │ get_token("BACKEND")
        ▼                                 ▼
   Graph /me (identity)          Authorization: Bearer  ──►  your backend
                                 (aud = backend, scp = access_as_user, user identity)
```

The code seam is small and all in `python/`:

| File | Role |
|---|---|
| `user_auth.py` | Builds the `Authorization` manager (GRAPH + optional BACKEND handlers) and `resolve_identity()` — the only OBO logic. |
| `agent.py` | When `OBO_ENABLED`, the message route requires Teams SSO (`auth_handlers=[GRAPH, BACKEND]`) and calls `resolve_identity()`. |
| `backends.py` | `call_backend()` threads the resolved `identity` to `respond()` (2-argument backends still work unchanged). |
| `app.py` | Builds `Authorization` from the existing MSAL connection manager when enabled. |
| `config.py` / `run.sh` / `.env.example` | The opt-in env knobs, all default off/empty. |

## Prerequisites

- The kit already deployed and working anonymously (see the main [README](../README.md)).
- **Azure CLI** (`az`) v2.60+, signed in to the tenant that owns the bot app (`az login`).
- Permission to update the bot's Microsoft Entra ID app registration and to grant admin consent.
- The bot's Microsoft Entra app id (the `clientId` in your `.env`) and your tenant id.

Set these shell variables once; every command below uses them:

```bash
BOT_APP_ID="<your-bot-entra-app-id>"   # the clientId from your .env
TENANT="<your-tenant-id>"              # the tenantId from your .env
```

## Part A — Identity (Teams SSO + Microsoft Graph)

This part resolves *who* the user is. It is enough for the identity-only mode.

### A1. Expose an API on the bot app

Teams SSO issues a token whose audience is the bot's own API (`api://botid-<BOT_APP_ID>`). Expose that API and an `access_as_user` scope, and pre-authorize the Microsoft Teams and Microsoft 365 client applications so sign-in is silent.

```bash
BOT_OBJ_ID=$(az ad app show --id "$BOT_APP_ID" --query id -o tsv)
SCOPE_ID=$(python3 -c 'import uuid;print(uuid.uuid4())')

cat > /tmp/expose-api.json <<JSON
{
  "identifierUris": ["api://botid-${BOT_APP_ID}"],
  "isFallbackPublicClient": true,
  "api": {
    "requestedAccessTokenVersion": 2,
    "oauth2PermissionScopes": [
      { "id": "${SCOPE_ID}", "type": "User", "value": "access_as_user", "isEnabled": true,
        "adminConsentDisplayName": "Access the agent as the signed-in user",
        "adminConsentDescription": "Allows the agent to act as the signed-in user.",
        "userConsentDisplayName": "Access the agent on your behalf",
        "userConsentDescription": "Allows the agent to act on your behalf." }
    ],
    "preAuthorizedApplications": [
      { "appId": "1fec8e78-bce4-4aaf-ab1b-5451cc387264", "delegatedPermissionIds": ["${SCOPE_ID}"] },
      { "appId": "5e3ce6c0-2b1f-4285-8d4b-75ee78787346", "delegatedPermissionIds": ["${SCOPE_ID}"] }
    ]
  }
}
JSON

az rest --method PATCH \
  --uri "https://graph.microsoft.com/v1.0/applications/${BOT_OBJ_ID}" \
  --headers "Content-Type=application/json" --body @/tmp/expose-api.json
```

> The two pre-authorized app ids are the standard Microsoft Teams and Microsoft 365 first-party clients. If your app registration already has an `identifierUris` value, run the scope creation and the `preAuthorizedApplications` update as two steps — the pre-authorization must reference a scope that already exists.

### A2. Add Microsoft Graph `User.Read` (delegated) and consent

```bash
# Add the delegated User.Read permission (Graph appId 00000003-0000-0000-c000-000000000000)
az ad app permission add --id "$BOT_APP_ID" \
  --api 00000003-0000-0000-c000-000000000000 \
  --api-permissions e1fe6dd8-ba31-4d61-89e7-88639da4683d=Scope

# Grant admin consent. If this no-ops in your tenant, create the grant directly:
BOT_SP_ID=$(az ad sp show --id "$BOT_APP_ID" --query id -o tsv)
GRAPH_SP_ID=$(az ad sp show --id 00000003-0000-0000-c000-000000000000 --query id -o tsv)
az rest --method POST --uri "https://graph.microsoft.com/v1.0/oauth2PermissionGrants" \
  --headers "Content-Type=application/json" \
  --body "{\"clientId\":\"${BOT_SP_ID}\",\"consentType\":\"AllPrincipals\",\"resourceId\":\"${GRAPH_SP_ID}\",\"scope\":\"User.Read openid profile\"}"
```

### A3. Create the GRAPH Azure Bot OAuth connection

Azure Bot Service performs the SSO→OBO exchange for this connection.

```bash
BOT_NAME="<your-bot-service-resource-name>"
BOT_RG="<your-bot-resource-group>"
SECRET="<your-bot-client-secret>"   # same value as clientSecret in .env

az bot authsetting create \
  --name "$BOT_NAME" --resource-group "$BOT_RG" \
  --setting-name GRAPH \
  --client-id "$BOT_APP_ID" --client-secret "$SECRET" \
  --service "Aadv2" \
  --provider-scope-string "User.Read" \
  --parameters tenantId="$TENANT" tokenExchangeUrl="api://botid-${BOT_APP_ID}"
```

### A4. Declare Teams SSO in the app manifest

Add a `webApplicationInfo` block to `appPackage/manifest.json` (the `__BOT_APP_ID__` token is substituted by `scripts/package-teams.sh`):

```json
"webApplicationInfo": {
  "id": "__BOT_APP_ID__",
  "resource": "api://botid-__BOT_APP_ID__"
}
```

Repackage and re-upload the Teams app:

```bash
./scripts/package-teams.sh "$BOT_APP_ID"
# upload appPackage/async-cea-starter.zip in the Teams admin center or via sideload
```

## Part B — OBO Bearer for Your Backend

Do this part when you want the backend to receive a real `Authorization: Bearer` token for **its own** audience. Skip it for identity-only.

### B1. Register the backend API app

```bash
BACKEND_APP_ID=$(az ad app create --display-name "my-backend-api" \
  --sign-in-audience AzureADMyOrg --query appId -o tsv)
az ad sp create --id "$BACKEND_APP_ID"
BACKEND_OBJ_ID=$(az ad app show --id "$BACKEND_APP_ID" --query id -o tsv)
B_SCOPE_ID=$(python3 -c 'import uuid;print(uuid.uuid4())')

cat > /tmp/backend-api.json <<JSON
{
  "identifierUris": ["api://${BACKEND_APP_ID}"],
  "api": {
    "requestedAccessTokenVersion": 2,
    "oauth2PermissionScopes": [
      { "id": "${B_SCOPE_ID}", "type": "User", "value": "access_as_user", "isEnabled": true,
        "adminConsentDisplayName": "Access the backend as the signed-in user",
        "adminConsentDescription": "Allows the agent to call the backend as the signed-in user.",
        "userConsentDisplayName": "Access the backend on your behalf",
        "userConsentDescription": "Allows the agent to call the backend on your behalf." }
    ],
    "preAuthorizedApplications": [
      { "appId": "${BOT_APP_ID}", "delegatedPermissionIds": ["${B_SCOPE_ID}"] }
    ]
  }
}
JSON
az rest --method PATCH \
  --uri "https://graph.microsoft.com/v1.0/applications/${BACKEND_OBJ_ID}" \
  --headers "Content-Type=application/json" --body @/tmp/backend-api.json
```

### B2. Grant the bot delegated access to the backend and consent

```bash
BOT_SP_ID=$(az ad sp show --id "$BOT_APP_ID" --query id -o tsv)
BACKEND_SP_ID=$(az ad sp show --id "$BACKEND_APP_ID" --query id -o tsv)

az ad app permission add --id "$BOT_APP_ID" \
  --api "$BACKEND_APP_ID" --api-permissions "${B_SCOPE_ID}=Scope"

az rest --method POST --uri "https://graph.microsoft.com/v1.0/oauth2PermissionGrants" \
  --headers "Content-Type=application/json" \
  --body "{\"clientId\":\"${BOT_SP_ID}\",\"consentType\":\"AllPrincipals\",\"resourceId\":\"${BACKEND_SP_ID}\",\"scope\":\"access_as_user\"}"
```

### B3. Create the BACKEND Azure Bot OAuth connection

```bash
az bot authsetting create \
  --name "$BOT_NAME" --resource-group "$BOT_RG" \
  --setting-name BACKEND \
  --client-id "$BOT_APP_ID" --client-secret "$SECRET" \
  --service "Aadv2" \
  --provider-scope-string "api://${BACKEND_APP_ID}/access_as_user" \
  --parameters tenantId="$TENANT" tokenExchangeUrl="api://botid-${BOT_APP_ID}"
```

> The BACKEND connection uses the **same** `tokenExchangeUrl` as GRAPH (`api://botid-<BOT_APP_ID>`), so no manifest change is needed beyond Part A — a single Teams SSO token drives both exchanges.

## Enabling It

Set the opt-in env values (in `.env` or the process environment; App Service settings in production):

```bash
OBO_ENABLED=true
GRAPH_OAUTH_CONNECTION=GRAPH
GRAPH_SCOPES=User.Read
# For the backend OBO bearer (leave empty for identity-only):
BACKEND_OAUTH_CONNECTION=BACKEND
BACKEND_API_SCOPE=api://<backend-app-id>/access_as_user
```

Run locally:

```bash
cd python && OBO_ENABLED=true BACKEND_OAUTH_CONNECTION=BACKEND \
  BACKEND_API_SCOPE="api://<backend-app-id>/access_as_user" ./run.sh
```

On start you should see: `[app] OBO enabled — Teams SSO required on the message route (graph=GRAPH, backend=BACKEND).`

## Verifying the Token Chain from the CLI

`python/scripts/verify_obo.py` proves the token chain without sending a Teams message. It mints real tokens in your tenant and decodes them claim by claim.

**Graph mode** (fastest — needs only `az login`):

```bash
cd python && .venv/bin/python scripts/verify_obo.py graph
```

It prints a delegated Microsoft Graph token (`idtyp=user`, `scp` present), calls `/me`, and shows the identity payload your backend would receive.

**OBO mode** (full On-Behalf-Of proof for the backend audience):

```bash
cd python && .venv/bin/python scripts/verify_obo.py obo \
  --backend-scope "api://<backend-app-id>/access_as_user"
```

It signs you in via device code for `api://botid-<BOT_APP_ID>/access_as_user` (the same token shape Teams SSO produces), performs a real On-Behalf-Of exchange to the backend scope, and shows the audience flip from the bot app to your backend API. Tokens are redacted unless you pass `--show-token`.

## Verifying in a Live Teams Turn

1. Start the agent with OBO enabled (above) and its channel reachable (tunnel or deployed).
2. Send any message from the installed Teams app — Teams SSO fires silently.
3. Watch the agent log. With the stub backend you will see a line like:

```
[backend] identity — upn=user@contoso.com oid=<guid> OBO-bearer=present
```

`OBO-bearer=present` confirms a real backend-audience token was minted and threaded to the backend. `none` means identity resolved but no BACKEND connection was configured.

### Validated proof

This pattern was validated against a live Azure Bot Service channel. A live Teams message produced, at the backend, a token with:

| Claim | Value | Meaning |
|---|---|---|
| `aud` | the backend API app id | The token is for **your backend**, not Microsoft Graph or the bot |
| `scp` | `access_as_user` | A **delegated** (user) token, not an application token |
| `oid` / `upn` | the signed-in user | The backend can **attribute and authorize** the specific user |
| client secret | **absent** | The bot's credential **never crossed** the boundary |

## Forwarding the Bearer to a Real Backend

The stub backend only logs the identity. To forward the bearer to a real HTTP backend, adopt `examples/http_backend.py`, which already prefers `identity.backend_token` as the `Authorization: Bearer` and includes the user claims in the request body:

```python
if identity is not None and getattr(identity, "backend_token", None):
    headers["Authorization"] = f"Bearer {identity.backend_token}"
payload["user"] = {"oid": identity.oid, "upn": identity.user_principal_name, "name": identity.display_name}
```

Your backend validates that bearer like any Microsoft Entra ID token: check the issuer, the audience (its own API), the `access_as_user` scope, and the signature — then read the user from the token.

## Phase 2 — Federated Identity (PingFederate and similar)

When workforce sign-in is federated (for example, with PingFederate), the most common model is that the federation provider handles only the interactive sign-in moment while **Microsoft Entra ID remains the token authority** for Microsoft 365, Teams, and the OBO exchange. In that model, **nothing in this guide changes** — the user simply authenticates through the federation provider before Microsoft Entra ID issues the token.

A different design is needed only for a specific downstream system that must trust tokens issued directly by another identity provider; there, add an OAuth 2.0 token-exchange bridge for that one target, without redesigning the sign-in path. The gating activity is an inventory: for each system the agent must call as the user, confirm whether it accepts a Microsoft Entra ID delegated token or requires a bridge.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| No reply to a Teams message after enabling OBO | A required SSO handler failed to sign in, so the route body never ran | Confirm the GRAPH (and BACKEND) connection exists and the manifest `webApplicationInfo` was uploaded; test the connection in the Azure portal (**Test connection**) |
| `OBO-bearer=none` in the log | `BACKEND_OAUTH_CONNECTION`/`BACKEND_API_SCOPE` unset, or the bot lacks consent to the backend scope | Complete Part B (grant + admin consent + BACKEND connection) |
| `verify_obo.py obo` fails with `invalid_grant`/`AADSTS65001` | The bot app is not consented for the target scope | Re-run the admin-consent step for that scope |
| Graph `/me` returns 401 in `verify_obo.py graph` | Stale `az` login | `az login` again, then retry |

## Next Steps

1. **Decide the mode** — identity-only (Part A) or identity + backend OBO bearer (Parts A and B).
2. **Run the CLI verifier** (`verify_obo.py graph`, then `obo --backend-scope …`) to confirm your tenant configuration before touching Teams.
3. **Enable OBO** in a non-production environment, send a live Teams turn, and confirm `OBO-bearer=present` in the log.
4. **Adopt `examples/http_backend.py`** (or add the same two lines to your backend) to forward the bearer, and implement token validation at the backend.
5. **Complete the downstream inventory** for any non-Microsoft-Entra targets and plan the Phase 2 bridge only where required.

---

> *This guide describes a recommended approach. Validate the final configuration through a proof-of-concept in your own tenant; app registration and consent policies vary by organization.*
