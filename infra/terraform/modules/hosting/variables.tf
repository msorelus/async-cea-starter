variable "app_service_plan_name" {
  description = "App Service plan name."
  type        = string
}

variable "web_app_name" {
  description = "Web App name."
  type        = string
}

variable "location" {
  description = "Azure region."
  type        = string
}

variable "resource_group_name" {
  description = "Resource group name."
  type        = string
}

variable "tags" {
  description = "Resource tags."
  type        = map(string)
}

variable "app_service_sku_name" {
  description = "App Service plan SKU."
  type        = string
  default     = "B1"
}

variable "managed_identity_resource_id" {
  description = "Resource ID of the user-assigned managed identity to attach."
  type        = string
}

variable "managed_identity_client_id" {
  description = "Client ID of the user-assigned managed identity."
  type        = string
}

variable "app_settings" {
  description = "Application settings for the web app."
  type        = map(string)
}

variable "app_service_subnet_id" {
  description = "Resource ID of the delegated subnet for regional VNet integration."
  type        = string
}

variable "key_vault_reference_identity_id" {
  description = "Resource ID of the identity used for Key Vault references."
  type        = string
}
