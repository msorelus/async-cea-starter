locals {
  workload      = var.workload_name
  env           = var.environment
  loc           = var.location_code
  suffix        = substr(sha1("${var.subscription_id}/${var.resource_group_name}"), 0, 8)
  tenant_id     = var.tenant_id != "" ? var.tenant_id : var.bot_app_tenant_id
  bot_tenant_id = var.bot_app_tenant_id != "" ? var.bot_app_tenant_id : var.tenant_id

  tags = {
    Environment = var.environment
    Owner       = var.owner
    CostCenter  = var.cost_center
    Application = var.application_name
  }

  names = {
    identity       = "id-${local.workload}-${local.env}-${local.loc}-001"
    storage        = "st${local.workload}${local.env}${local.suffix}"
    keyVault       = "kv-${local.workload}-${local.env}-${substr(local.suffix, 0, 6)}"
    bot            = "bot-${local.workload}-${local.env}-${local.loc}-${substr(local.suffix, 0, 4)}"
    appServicePlan = "asp-${local.workload}-${local.env}-${local.loc}-001"
    webApp         = "app-${local.workload}-${local.env}-${local.suffix}"
    vnet           = "vnet-${local.workload}-${local.env}-${local.loc}-001"
    peKeyVault     = "pe-kv-${local.workload}-${local.env}-${local.loc}-001"
    peBlob         = "pe-blob-${local.workload}-${local.env}-${local.loc}-001"
  }

  web_app_host_name      = "${local.names.webApp}.azurewebsites.net"
  bot_messaging_endpoint = "https://${local.web_app_host_name}/api/messages"
  bot_secret_uri         = "${module.keyvault.uri}secrets/BotAppSecret/"

  bot_app_settings = {
    clientId                       = var.bot_app_id
    tenantId                       = local.bot_tenant_id
    clientSecret                   = var.bot_app_id == "" ? "" : "@Microsoft.KeyVault(SecretUri=${local.bot_secret_uri})"
    AZURE_CLIENT_ID                = module.identity.client_id
    AZURE_STORAGE_BLOB_ENDPOINT    = module.storage.blob_endpoint
    STATE_CONTAINER_NAME           = var.state_container_name
    ASYNC_MODE                     = "true"
    STUB_DELAY_SECONDS             = "30"
    SCM_DO_BUILD_DURING_DEPLOYMENT = "true"
  }
}

module "identity" {
  source = "./modules/identity"

  name                = local.names.identity
  location            = var.location
  resource_group_name = var.resource_group_name
  tags                = local.tags
}

module "storage" {
  source = "./modules/storage"

  name                          = local.names.storage
  location                      = var.location
  resource_group_name           = var.resource_group_name
  tags                          = local.tags
  state_container_name          = var.state_container_name
  managed_identity_principal_id = module.identity.principal_id
  subscription_id               = var.subscription_id
}

module "keyvault" {
  source = "./modules/keyvault"

  name                          = local.names.keyVault
  location                      = var.location
  resource_group_name           = var.resource_group_name
  tags                          = local.tags
  tenant_id                     = local.tenant_id
  managed_identity_principal_id = module.identity.principal_id
  subscription_id               = var.subscription_id
}

module "network" {
  source = "./modules/network"

  vnet_name                       = local.names.vnet
  location                        = var.location
  resource_group_name             = var.resource_group_name
  tags                            = local.tags
  key_vault_id                    = module.keyvault.id
  storage_account_id              = module.storage.id
  key_vault_private_endpoint_name = local.names.peKeyVault
  blob_private_endpoint_name      = local.names.peBlob
}

module "hosting" {
  source = "./modules/hosting"
  count  = var.bot_app_id == "" ? 0 : 1

  app_service_plan_name           = local.names.appServicePlan
  web_app_name                    = local.names.webApp
  location                        = var.location
  resource_group_name             = var.resource_group_name
  tags                            = local.tags
  app_service_sku_name            = var.app_service_sku_name
  managed_identity_resource_id    = module.identity.id
  managed_identity_client_id      = module.identity.client_id
  app_settings                    = local.bot_app_settings
  app_service_subnet_id           = module.network.app_service_subnet_id
  key_vault_reference_identity_id = module.identity.id
}

module "bot" {
  source = "./modules/bot"
  count  = var.bot_app_id == "" ? 0 : 1

  name                = local.names.bot
  resource_group_name = var.resource_group_name
  tags                = local.tags
  display_name        = var.bot_display_name
  endpoint            = local.bot_messaging_endpoint
  bot_app_id          = var.bot_app_id
  bot_app_tenant_id   = local.bot_tenant_id
}
