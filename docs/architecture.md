# Architecture

## Overview

The Async CEA Starter is a **custom-engine agent (CEA)** built on the M365 Agents SDK for Python.  It demonstrates the **async/proactive long-running pattern** on Azure Bot Service, serving both Microsoft Teams and M365 Copilot surfaces from a single codebase.

```text
┌──────────────────────────────────────────────────────────────────────────┐
│  User (Teams / M365 Copilot)                                           │
└──────────┬───────────────────────────────────────────────────┬──────────┘
           │  message                                         ▲  proactive
           ▼                                                  │  final answer
┌──────────────────────┐                                      │
│  Azure Bot Service   │  (MsTeamsChannel + M365Extensions)   │
└──────────┬───────────┘                                      │
           │  POST /api/messages                              │
           ▼                                                  │
┌──────────────────────────────────────────────────────────────┤
│  App Service (Python 3.12, aiohttp)                         │
│                                                             │
│  ┌─────────────┐   ack <15s   ┌──────────────────────┐     │
│  │  agent.py   │ ──────────── │  async_reply.py      │     │
│  │  (surface)  │              │  handle_async_turn()  │     │
│  └─────────────┘              └──────────┬───────────┘     │
│                                          │                  │
│                          asyncio.create_task (detached)     │
│                                          │                  │
│                               ┌──────────▼───────────┐     │
│                               │  backends.py         │     │
│                               │  StubBackend         │     │
│                               │  (your backend here) │     │
│                               └──────────┬───────────┘     │
│                                          │                  │
│                          continue_conversation()            │
│                                          │                  │
│                               ┌──────────▼───────────┐     │
│                               │  BlobStorage         │     │
│                               │  (ConversationRef)   │     │
│                               └──────────────────────┘     │
└─────────────────────────────────────────────────────────────┘
           │                              │
    ┌──────▼──────┐              ┌────────▼────────┐
    │  Key Vault  │              │  Blob Storage   │
    │  (bot       │              │  (conversation  │
    │   secret)   │              │   references)   │
    └─────────────┘              └─────────────────┘
```

## Async/Proactive Pattern

This is the core value of the kit.  The flow for every user message:

1. **Ack** — `handle_async_turn()` sends a "working on it" message within the 15-second Teams turn budget and returns HTTP 200 immediately.
2. **Persist** — The `ConversationReference` is stored in Blob Storage (or `MemoryStorage` locally) so the bot can reply out-of-band.
3. **Detached worker** — `asyncio.create_task()` launches the backend call without awaiting it in the turn handler.  The long-running job (30 s+ by default) runs in the background.
4. **Proactive delivery** — When the backend returns, `continue_conversation()` delivers the final answer back into the original thread — on both Teams and M365 Copilot.

## Infrastructure

All infrastructure is provisioned via parameterized Bicep (`infra/`):

| Module | Purpose |
|--------|---------|
| `identity.bicep` | User-assigned managed identity (UAMI) for keyless auth |
| `storage.bicep` | Azure Storage account + blob container for conversation state |
| `keyvault.bicep` | Azure Key Vault for the bot client secret |
| `network.bicep` | VNet + private endpoints for Key Vault and Blob Storage |
| `bot.bicep` | Azure Bot Service + MsTeamsChannel + M365Extensions channel |
| `hosting.bicep` | App Service plan + web app (Python 3.12, `alwaysOn`) |

### Network Hardening (D1)

The kit retains the production-grade network posture from the original POC:

- App Service has **regional VNet integration** (routes all traffic through the VNet)
- Key Vault and Blob Storage are reached via **private endpoints**
- After initial deployment (which seeds the Key Vault secret over public access), public network access is **disabled** on both Key Vault and Storage
- The web app is restarted to re-resolve the Key Vault reference over the private endpoint

This is a multi-step deploy sequence — see [Manual Steps](manual-steps.md#3-network-lockdown-sequence-d1).

## Dual Surface (Teams + M365 Copilot)

The Python code is **surface-agnostic** — it handles whatever activity arrives at `/api/messages`.  The dual-surface behavior is controlled entirely by:

1. **Manifest** (`appPackage/manifest.json`) — includes `copilotAgents.customEngineAgents` section
2. **Bot channels** — both `MsTeamsChannel` and `M365Extensions` are provisioned in `bot.bicep`

## Next Steps

- [Deploy the kit](../README.md#deploy)
- [Swap the backend](backend-swap.md)
- [Troubleshooting](troubleshooting.md)
