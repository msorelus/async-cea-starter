locals {
  blob_data_contributor_role_id = "ba92f5b4-2d11-453d-a403-e96b0029c9fe"
}

resource "azurerm_storage_account" "storage" {
  name                            = var.name
  location                        = var.location
  resource_group_name             = var.resource_group_name
  tags                            = var.tags
  account_kind                    = "StorageV2"
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
  public_network_access_enabled   = false
}

resource "azurerm_storage_container" "container" {
  name                  = var.state_container_name
  storage_account_id    = azurerm_storage_account.storage.id
  container_access_type = "private"
}

resource "azurerm_role_assignment" "blob_data_contributor" {
  scope              = azurerm_storage_account.storage.id
  role_definition_id = "/subscriptions/${var.subscription_id}/providers/Microsoft.Authorization/roleDefinitions/${local.blob_data_contributor_role_id}"
  principal_id       = var.managed_identity_principal_id
  principal_type     = "ServicePrincipal"
}
