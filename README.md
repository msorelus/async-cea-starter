# Async CEA Starter

A sanitized, reproducible reference kit for building **async custom-engine agents (CEAs)** on Azure Bot Service with the M365 Agents SDK for Python.  Ships dual-surface support (Microsoft Teams + M365 Copilot), an async/proactive long-running pattern, parameterized Bicep infrastructure, and an Agent 365 registration runbook.

> **Validation status:** Parity-validated on 2026-06-18. The packaged kit was run against a live Azure Bot Service channel and confirmed to reproduce the async behavior on **both** Microsoft Teams and M365 Copilot — acknowledgement in under 15 seconds, followed by the proactive final answer delivered back into the original thread on each surface.

## What It Does

1. User sends a message in **Teams** or **M365 Copilot**
2. The bot **acknowledges in < 15 seconds** ("Working on it…")
3. A background worker runs the long job (30 s+ by default — the stub backend)
4. The **final answer is delivered proactively** back into the original thread

This pattern survives the Teams 15-second turn timeout and works identically on both surfaces.

## Prerequisites

- **Azure subscription** with permissions to create resources
- **Microsoft Entra ID** directory permissions (to create an app registration)
- **Azure CLI** (`az`) v2.60+ with the Bicep extension
- **Python 3.12+** (for local development)
- **jq** (used by deploy script)
- A region that supports App Service + VNet integration + private endpoints

## Quick Start

```bash
# 1. Clone the kit
git clone <this-repo-url> && cd async-cea-starter

# 2. Fill in your parameters
cp .env.example .env
# Edit .env with your bot creds (after step 3)
# Edit infra/main.bicepparam with your workload name, region, owner, etc.

# 3. Deploy
az login
RG=<your-resource-group> ./scripts/deploy.sh

# 4. Manual steps (post-deploy)
# See docs/manual-steps.md:
#   - Upload the Teams app package
#   - Register the Entra Agent ID (docs/agent-365-runbook.md)
```

## Project Structure

```text
async-cea-starter/
├── python/                     # Python CEA runtime
│   ├── app.py                  # Composition root (aiohttp host: /api/messages + /healthz)
│   ├── agent.py                # Teams/M365 Copilot surface (backend-agnostic)
│   ├── backends.py             # AIBackend protocol + StubBackend (swap seam)
│   ├── async_reply.py          # Async/proactive long-running pattern
│   ├── config.py               # Typed runtime configuration
│   ├── obs.py                  # Observability seam (no-op by default)
│   ├── requirements.txt        # Python dependencies
│   └── run.sh                  # Local run script
├── infra/                      # Infrastructure as Code
│   ├── main.bicep              # Bicep orchestrator
│   ├── main.bicepparam         # Parameter file (fill in your values)
│   ├── modules/                # Bicep modules
│   │   ├── identity.bicep      # User-assigned managed identity
│   │   ├── storage.bicep       # Azure Blob Storage (conversation state)
│   │   ├── keyvault.bicep      # Azure Key Vault (bot secret)
│   │   ├── network.bicep       # VNet + private endpoints
│   │   ├── bot.bicep           # Azure Bot + Teams + M365Extensions channels
│   │   └── hosting.bicep       # App Service (Python 3.12)
│   └── terraform/              # Terraform port — azurerm 4.78 + azapi 2.10 (Bicep parity)
│       ├── main.tf             # Orchestrator (mirrors main.bicep)
│       ├── variables.tf        # Input variables (parameter parity)
│       ├── outputs.tf          # Stack outputs
│       ├── versions.tf         # Provider/version pins
│       ├── modules/            # identity · storage · keyvault · network · bot · hosting
│       └── README.md           # Terraform port notes
├── appPackage/                 # Teams/M365 Copilot manifest
│   ├── manifest.json           # Dual-surface manifest (v1.21)
│   ├── color.png
│   └── outline.png
├── scripts/
│   ├── deploy.sh               # End-to-end deploy script
│   ├── package-teams.sh        # Build the Teams app package
│   ├── validate_manifest.py    # Dual-surface manifest structural check
│   └── scrub_gate.sh           # Fail on any leaked live identifier
├── docs/
│   ├── architecture.md         # Architecture and async/proactive pattern
│   ├── operations.md           # Monitoring, scaling/HA, rotation, rollback
│   ├── security.md             # Identity model, RBAC, secrets, threat model
│   ├── manual-steps.md         # Post-deploy manual steps
│   ├── agent-365-runbook.md    # Entra Agent ID + Agent 365 registration
│   ├── backend-swap.md         # How to replace the stub backend
│   └── troubleshooting.md      # Common issues and fixes
├── tests/                      # Pytest suite (excluded from the deploy zip)
├── examples/
│   └── http_backend.py         # Ready-to-copy real HTTP backend (any cloud)
├── .github/workflows/ci.yml    # Lint, tests, bicep build, manifest, scrub gate
├── AGENTS.md                   # Instructions for AI coding agents
├── pyproject.toml              # Pytest + ruff configuration
├── requirements-dev.txt        # Dev/test-only dependencies
├── .env.example                # Environment template
├── .gitignore
└── README.md
```

## Deploy

The deploy script (`scripts/deploy.sh`) performs these steps:

1. Creates (or reuses) a **bot Entra app registration** (SingleTenant)
2. Runs `az deployment group create` with the Bicep template
3. Packages the Python app and runs `az webapp deploy --type zip`
4. Builds the Teams app package
5. Locks down Key Vault + Storage to private endpoints (D1 network hardening)

See [docs/manual-steps.md](docs/manual-steps.md) for the steps that follow.

## Swap the Backend

The kit ships a stub backend (`StubBackend`) that simulates a long-running agent with `asyncio.sleep()`.  To replace it with your real agent, see [docs/backend-swap.md](docs/backend-swap.md).

The swap seam is in `python/backends.py` — look for the comment:

```text
## REPLACE WITH YOUR REAL LONG-RUNNING AGENT
```

## Development

Run the checks locally (they mirror the CI workflow in `.github/workflows/ci.yml`):

```bash
# Install dev/test dependencies
pip install -r python/requirements.txt -r requirements-dev.txt

# Unit tests (lightweight fakes — no Azure or network required)
pytest

# Lint
ruff check .

# Infrastructure compiles, manifest is dual-surface, no leaked identifiers
az bicep build --file infra/main.bicep
python scripts/validate_manifest.py
bash scripts/scrub_gate.sh
```

A liveness probe is exposed at `GET /healthz` (anonymous, returns `{"status":"ok"}`) and wired to App Service health checks.

Working with an AI coding agent on this repo? See [AGENTS.md](AGENTS.md) for the golden rule and guardrails.

## End-State Checklist

After completing the deploy + manual steps + Agent 365 runbook, verify:

| # | Check | Probe |
|---|-------|-------|
| (a) | Bot Entra app (client) ID exists | `az bot show -n <bot-name> -g <rg> --query properties.msaAppId -o tsv` |
| (b) | Separate Entra Agent ID exists | `GET https://graph.microsoft.com/v1.0/applications?$filter=displayName eq '<agent-display-name>'&$select=appId` |
| (c) | Teams returns proactive final answer | Send a message in Teams → observe ack → wait → observe final answer |
| (d) | M365 Copilot returns proactive final answer | Send a message in M365 Copilot → observe ack → wait → observe final answer |
| (e) | Agent visible in Agent 365 admin center | Navigate to [Agent 365 admin center](https://admin.microsoft.com) (requires E5 entitlement). **Fallback:** Microsoft Entra admin center → Applications → Agent blueprints |

## Documentation

| Document | Description |
|----------|-------------|
| [Architecture](docs/architecture.md) | System architecture, async/proactive pattern, infrastructure modules |
| [Operations](docs/operations.md) | Monitoring, scaling and availability, secret rotation, rollback |
| [Security](docs/security.md) | Identity model, least-privilege RBAC, secrets, network posture, threat model |
| [User Identity / OBO](docs/user-identity-obo.md) | Opt-in: act as the signed-in user via Teams SSO + On-Behalf-Of, with a CLI verifier |
| [Manual Steps](docs/manual-steps.md) | Post-deploy: Teams publish, M365Extensions channel, network lockdown |
| [Agent 365 Runbook](docs/agent-365-runbook.md) | Mint Entra Agent ID + register in Agent 365 |
| [Backend Swap](docs/backend-swap.md) | Replace the stub with your real long-running agent |
| [Troubleshooting](docs/troubleshooting.md) | Common issues, smoke tests, log access |

## Next Steps

1. Deploy the infrastructure and code using the [Quick Start](#quick-start) above
2. Complete the [manual steps](docs/manual-steps.md)
3. Register the Entra Agent ID using the [Agent 365 Runbook](docs/agent-365-runbook.md)
4. Verify the [end-state checklist](#end-state-checklist)
5. [Swap the backend](docs/backend-swap.md) with your real agent
