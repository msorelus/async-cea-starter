output "web_app_name" {
  value = azurerm_linux_web_app.web_app.name
}

output "default_host_name" {
  value = azurerm_linux_web_app.web_app.default_hostname
}

output "web_app_url" {
  value = "https://${azurerm_linux_web_app.web_app.default_hostname}"
}
