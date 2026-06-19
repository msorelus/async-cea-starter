output "vnet_name" {
  value = azurerm_virtual_network.vnet.name
}

output "app_service_subnet_id" {
  value = azurerm_subnet.appsvc.id
}
