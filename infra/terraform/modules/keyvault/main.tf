locals {
  secrets_user_role_id = "4633458b-17de-408a-b874-0445c86b69e6"
}

resource "azurerm_key_vault" "vault" {
  name                          = var.name
  location                      = var.location
  resource_group_name           = var.resource_group_name
  tags                          = var.tags
  tenant_id                     = var.tenant_id
  sku_name                      = "standard"
  enable_rbac_authorization     = true
  soft_delete_retention_days    = 7
  public_network_access_enabled = false
}

resource "azurerm_role_assignment" "secrets_user" {
  scope              = azurerm_key_vault.vault.id
  role_definition_id = "/subscriptions/${var.subscription_id}/providers/Microsoft.Authorization/roleDefinitions/${local.secrets_user_role_id}"
  principal_id       = var.managed_identity_principal_id
  principal_type     = "ServicePrincipal"
}
