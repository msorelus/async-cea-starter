variable "vnet_name" {
  description = "Virtual network name."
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

variable "key_vault_id" {
  description = "Resource ID of the Key Vault to expose via a private endpoint."
  type        = string
}

variable "storage_account_id" {
  description = "Resource ID of the Storage account to expose via a blob private endpoint."
  type        = string
}

variable "key_vault_private_endpoint_name" {
  description = "Name of the Key Vault private endpoint."
  type        = string
}

variable "blob_private_endpoint_name" {
  description = "Name of the Storage blob private endpoint."
  type        = string
}

variable "address_prefix" {
  description = "VNet address space."
  type        = string
  default     = "10.40.0.0/16"
}

variable "app_service_subnet_prefix" {
  description = "App Service regional VNet integration subnet prefix."
  type        = string
  default     = "10.40.1.0/24"
}

variable "private_endpoint_subnet_prefix" {
  description = "Private endpoint subnet prefix."
  type        = string
  default     = "10.40.2.0/24"
}
