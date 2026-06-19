output "id" {
  value = azurerm_user_assigned_identity.uami.id
}

output "name" {
  value = azurerm_user_assigned_identity.uami.name
}

output "principal_id" {
  value = azurerm_user_assigned_identity.uami.principal_id
}

output "client_id" {
  value = azurerm_user_assigned_identity.uami.client_id
}
