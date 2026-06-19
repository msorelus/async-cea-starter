output "name" {
  value = azurerm_storage_account.storage.name
}

output "id" {
  value = azurerm_storage_account.storage.id
}

output "blob_endpoint" {
  value = azurerm_storage_account.storage.primary_blob_endpoint
}

output "state_container_name" {
  value = azurerm_storage_container.container.name
}
