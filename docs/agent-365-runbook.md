# Agent 365 Registration Runbook

This runbook walks you through minting an **Entra Agent ID** (via the Agent Identity Blueprint API) and registering the agent in **Agent 365** so it appears in the admin center.

> **Important:** This is a manual, docs-only process — the kit ships no automation for these steps.  Run each command in the order shown, substituting your own values.

## Prerequisites

- An Azure tenant with Microsoft Entra ID
- A user account with directory permissions to create applications
- The bot Entra app (client) ID from your deployment (output of `scripts/deploy.sh`)
- **Agent 365 admin-center visibility** requires an E5-tier entitlement on the tenant. If your tenant does not have Agent 365, the Entra "Agent blueprints" blade is the entitlement-free fallback view.

## Step 1: Obtain a Token with the Right Scope

The scope **`AgentRegistration.ReadWrite.All`** is NOT available in the standard `az` CLI token.  You must obtain a token via device-code flow using the **Graph CLI client ID**:

```text
Client ID: 14d82eec-204b-4c2f-b7e8-296a70dab67e
```

Example (using the Microsoft Graph CLI or any MSAL device-code flow):

```bash
# Using mgc (Microsoft Graph CLI):
mgc login --scopes "AgentRegistration.ReadWrite.All"

# Or via a manual device-code flow against the Graph CLI client:
# Scope: https://graph.microsoft.com/AgentRegistration.ReadWrite.All
# Client ID: 14d82eec-204b-4c2f-b7e8-296a70dab67e
```

Save the resulting access token for the API calls below.

## Step 2: Mint the Entra Agent Identity Blueprint

Create the Agent Identity Blueprint application.  This produces a new **appId** — your **Agent ID** (separate from the bot Entra app ID).

```http
POST https://graph.microsoft.com/v1.0/applications/microsoft.graph.agentIdentityBlueprint
OData-Version: 4.0
Content-Type: application/json
Authorization: Bearer <token>

{
  "displayName": "Async CEA Starter Agent",
  "owners@odata.bind": [
    "https://graph.microsoft.com/v1.0/users/<your-user-object-id>"
  ],
  "sponsors@odata.bind": [
    "https://graph.microsoft.com/v1.0/users/<your-user-object-id>"
  ]
}
```

The response contains the blueprint `appId` — this is your **Agent ID**.  Save it:

```text
Agent ID (blueprint appId): <response.appId>
```

## Step 3: Create the Service Principal

```http
POST https://graph.microsoft.com/v1.0/servicePrincipals/microsoft.graph.agentIdentityBlueprintPrincipal
Content-Type: application/json
Authorization: Bearer <token>

{
  "appId": "<agent-id-from-step-2>"
}
```

## Step 4: Add a Password (for Local / Test Use)

```http
POST https://graph.microsoft.com/v1.0/applications/<blueprint-object-id>/addPassword
Content-Type: application/json
Authorization: Bearer <token>

{
  "passwordCredential": {
    "displayName": "local-test-secret"
  }
}
```

## Step 5: Register in Agent 365

Register the agent so it appears in the Agent 365 admin center (or in the Entra "Agent blueprints" blade if the tenant lacks the E5 entitlement).

> **Critical:** The `agentCard.provider` field **MUST be an OBJECT** `{ "organization": "...", "url": "..." }`.  Passing a plain string causes an **HTTP 500** error.  The Microsoft Learn documentation example that shows `provider` as a string is incorrect.

```http
POST https://graph.microsoft.com/beta/copilot/agentRegistrations
Content-Type: application/json
Authorization: Bearer <token>

{
  "displayName": "Async CEA Starter",
  "managedByAppId": "<your-bot-entra-app-id>",
  "agentIdentityBlueprintId": "<agent-id-from-step-2>",
  "agentCard": {
    "title": "Async CEA Starter",
    "description": "Async custom-engine agent with proactive replies.",
    "provider": {
      "organization": "<Your Organization Name>",
      "url": "https://<your-webapp>.azurewebsites.net"
    }
  }
}
```

## Verification

After completing all steps, verify:

1. **Entra Agent ID exists:**

   ```bash
   # Via Graph Explorer or mgc:
   GET https://graph.microsoft.com/v1.0/applications?$filter=displayName eq 'Async CEA Starter Agent'&$select=appId,displayName
   ```

2. **Agent 365 admin center** (requires E5-tier entitlement):
   Navigate to the [Agent 365 admin center](https://admin.microsoft.com) and confirm the agent appears.

3. **Entra fallback** (no E5 required):
   In the [Microsoft Entra admin center](https://entra.microsoft.com), navigate to **Applications → Agent blueprints** to see the registered agent.

## Next Steps

- Return to the [end-state checklist](../README.md#end-state-checklist) and verify all five items
- Send a test message in Teams and M365 Copilot to confirm the proactive reply flow
