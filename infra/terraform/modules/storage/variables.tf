variable "name" {
  description = "Storage account name."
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

variable "state_container_name" {
  description = "Blob container used for bot conversation state."
  type        = string
  default     = "bot-state"
}

variable "managed_identity_principal_id" {
  description = "Principal ID of the workload managed identity granted blob data access."
  type        = string
}

variable "subscription_id" {
  description = "Subscription ID for role definition IDs."
  type        = string
}
