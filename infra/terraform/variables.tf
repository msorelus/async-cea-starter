variable "workload_name" {
  description = "Short workload token used in CAF resource names (lowercase, <= 6 chars)."
  type        = string
}

variable "environment" {
  description = "Environment moniker."
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "test", "staging", "prod"], var.environment)
    error_message = "environment must be one of dev, test, staging, or prod."
  }
}

variable "location" {
  description = "Azure region."
  type        = string
}

variable "location_code" {
  description = "Region short code used in resource names."
  type        = string
  default     = "eus2"
}

variable "owner" {
  description = "Resource owner tag."
  type        = string
}

variable "cost_center" {
  description = "Cost center tag."
  type        = string
  default     = "engineering"
}

variable "application_name" {
  description = "Friendly application name tag."
  type        = string
  default     = "async-cea-starter"
}

variable "bot_app_id" {
  description = "Microsoft Entra app client ID for the Azure Bot. Empty skips bot and hosting resources."
  type        = string
  default     = ""
}

variable "bot_app_secret" {
  description = "Microsoft Entra app client secret for parity with Bicep input. Not consumed by Terraform; deploy.terraform.sh seeds Key Vault."
  type        = string
  default     = ""
  sensitive   = true
}

variable "bot_app_tenant_id" {
  description = "Microsoft Entra tenant ID for the SingleTenant bot."
  type        = string
  default     = ""
}

variable "app_service_sku_name" {
  description = "App Service plan SKU."
  type        = string
  default     = "B1"
}

variable "state_container_name" {
  description = "Blob container name for bot conversation state."
  type        = string
  default     = "bot-state"
}

variable "bot_display_name" {
  description = "Bot display name shown to users in Teams and Microsoft 365 Copilot."
  type        = string
  default     = "Async CEA Starter"
}

variable "subscription_id" {
  description = "Azure subscription ID used for deterministic names and role definition IDs."
  type        = string
}

variable "resource_group_name" {
  description = "Existing resource group where resources are deployed."
  type        = string
}

variable "tenant_id" {
  description = "Tenant ID for Key Vault. Defaults to bot_app_tenant_id when omitted by callers."
  type        = string
  default     = ""
}
