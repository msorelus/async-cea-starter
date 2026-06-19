terraform {
  required_providers {
    azapi = {
      source = "Azure/azapi"
    }
  }
}

resource "azurerm_bot_service_azure_bot" "bot" {
  name                    = var.name
  resource_group_name     = var.resource_group_name
  location                = "global"
  tags                    = var.tags
  sku                     = "F0"
  display_name            = var.display_name
  endpoint                = var.endpoint
  microsoft_app_id        = var.bot_app_id
  microsoft_app_type      = "SingleTenant"
  microsoft_app_tenant_id = var.bot_app_tenant_id
}

resource "azurerm_bot_channel_ms_teams" "teams" {
  bot_name            = azurerm_bot_service_azure_bot.bot.name
  location            = azurerm_bot_service_azure_bot.bot.location
  resource_group_name = var.resource_group_name
}

resource "azapi_resource" "m365" {
  type                      = "Microsoft.BotService/botServices/channels@2022-09-15"
  parent_id                 = azurerm_bot_service_azure_bot.bot.id
  name                      = "M365Extensions"
  location                  = "global"
  schema_validation_enabled = false

  body = {
    properties = {
      channelName = "M365Extensions"
      properties  = {}
    }
  }
}
