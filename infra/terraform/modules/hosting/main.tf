resource "azurerm_service_plan" "plan" {
  name                = var.app_service_plan_name
  location            = var.location
  resource_group_name = var.resource_group_name
  tags                = var.tags
  os_type             = "Linux"
  sku_name            = var.app_service_sku_name
}

resource "azurerm_linux_web_app" "web_app" {
  name                            = var.web_app_name
  location                        = var.location
  resource_group_name             = var.resource_group_name
  tags                            = var.tags
  service_plan_id                 = azurerm_service_plan.plan.id
  https_only                      = true
  key_vault_reference_identity_id = var.key_vault_reference_identity_id
  virtual_network_subnet_id       = var.app_service_subnet_id
  app_settings                    = var.app_settings

  identity {
    type         = "UserAssigned"
    identity_ids = [var.managed_identity_resource_id]
  }

  site_config {
    always_on                         = true
    health_check_path                 = "/healthz"
    health_check_eviction_time_in_min = 2
    vnet_route_all_enabled            = true
    ftps_state                        = "Disabled"
    minimum_tls_version               = "1.2"
    http2_enabled                     = true
    app_command_line                  = "python app.py"

    application_stack {
      python_version = "3.12"
    }
  }
}
