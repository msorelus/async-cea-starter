# Terraform Infrastructure Port

## Executive Summary

This Terraform implementation is a one-to-one, additive port of the Async CEA Starter Bicep infrastructure. It keeps the same module shape, CAF naming pattern, tags, outputs, private networking posture, and bot/hosting gate while leaving the existing Bicep deployment path untouched.

The port uses `hashicorp/azurerm` 4.78.0 for native Azure resources and `Azure/azapi` 2.10.0 only for the Microsoft 365 Extensions bot channel that has no native azurerm resource.

## Inputs and Variables

| Variable | Default | Description |
|---|---:|---|
| `workload_name` | n/a | Short workload token used in CAF resource names. |
| `environment` | `dev` | Environment moniker: `dev`, `test`, `staging`, or `prod`. |
| `location` | n/a | Azure region for regional resources. |
| `location_code` | `eus2` | Short region code used in resource names. |
| `owner` | n/a | Owner tag value. |
| `cost_center` | `engineering` | CostCenter tag value. |
| `application_name` | `async-cea-starter` | Application tag value. |
| `bot_app_id` | `""` | Microsoft Entra app client ID. Empty skips hosting and bot resources. |
| `bot_app_secret` | `""` | Bicep-parity input only; Terraform does not consume it. The deploy script seeds Key Vault. |
| `bot_app_tenant_id` | `""` | Tenant ID for the SingleTenant bot. |
| `app_service_sku_name` | `B1` | App Service plan SKU. |
| `state_container_name` | `bot-state` | Storage container used for conversation state. |
| `bot_display_name` | `Async CEA Starter` | Bot display name shown in Teams and Microsoft 365 Copilot. |
| `subscription_id` | n/a | Azure subscription ID used by the provider and deterministic suffix. |
| `resource_group_name` | n/a | Existing resource group name. |
| `tenant_id` | `""` | Key Vault tenant ID; defaults to `bot_app_tenant_id` when omitted. |

## Init, Plan, and Apply Flow

Run from the repository root after authenticating with Azure CLI and creating the target resource group:

```bash
terraform -chdir=infra/terraform init
```

```bash
terraform -chdir=infra/terraform plan \
  -var="subscription_id=<subscription-id>" \
  -var="resource_group_name=<resource-group>" \
  -var="workload_name=cea" \
  -var="location=eastus2" \
  -var="owner=<owner>"
```

```bash
terraform -chdir=infra/terraform apply \
  -var="subscription_id=<subscription-id>" \
  -var="resource_group_name=<resource-group>" \
  -var="workload_name=cea" \
  -var="location=eastus2" \
  -var="owner=<owner>"
```

Use `scripts/deploy.terraform.sh` for the full bot path. It creates or reuses the Microsoft Entra app, applies Terraform, briefly opens Key Vault public network access to seed `BotAppSecret`, zip-deploys the Python app, packages Teams assets, and restarts the web app.

## State Backend Note

`versions.tf` includes a commented `backend "azurerm" {}` placeholder. Before team use, provision a dedicated remote state storage account and uncomment/fill that block; do not store state with secrets in source control.

## Validation Gates / Open Spikes

| ID | Status | Notes |
|---|---|---|
| SP1 | Open | Validate whether `az keyvault secret set` can succeed against a vault with `public_network_access_enabled=false`. If yes, remove the deploy script's brief public window. |
| SP2 | Open | Fresh user-assigned managed identity replication can cause first-apply `PrincipalNotFound` on role assignments. Retry `terraform apply`; if repeatable, add `hashicorp/time` `time_sleep` as an explicit deviation. |
| SP3 | Open | Run live `terraform plan` against a fresh resource group and compare resource graph parity with the Bicep deployment. Offline `terraform validate` is the current gate. |
| SP4 | Open | Run `scripts/deploy.terraform.sh` end-to-end, confirm Key Vault references resolve over VNet integration, and confirm the bot responds in Teams and Microsoft 365 Copilot. |

## Next Steps

1. Run the offline gates: `terraform fmt -check -recursive` and `terraform validate`.
2. Configure the remote `azurerm` backend before shared use.
3. Execute the SP3/SP4 live validation in a fresh resource group.
