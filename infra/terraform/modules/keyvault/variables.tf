variable "name" {
  description = "Key Vault name."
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

variable "tenant_id" {
  description = "Microsoft Entra tenant ID."
  type        = string
}

variable "managed_identity_principal_id" {
  description = "Principal ID of the workload managed identity granted secret read access."
  type        = string
}

variable "subscription_id" {
  description = "Subscription ID for role definition IDs."
  type        = string
}
