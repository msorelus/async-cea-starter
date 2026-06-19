variable "name" {
  description = "Azure Bot resource name."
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

variable "display_name" {
  description = "Bot display name shown to users."
  type        = string
}

variable "endpoint" {
  description = "Messaging endpoint."
  type        = string
}

variable "bot_app_id" {
  description = "Microsoft Entra app client ID backing the bot."
  type        = string
}

variable "bot_app_tenant_id" {
  description = "Microsoft Entra tenant ID for SingleTenant bots."
  type        = string
}
