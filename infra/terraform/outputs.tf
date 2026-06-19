output "storageBlobEndpoint" {
  value = module.storage.blob_endpoint
}

output "storageAccountName" {
  value = module.storage.name
}

output "stateContainerName" {
  value = module.storage.state_container_name
}

output "keyVaultName" {
  value = module.keyvault.name
}

output "managedIdentityClientId" {
  value = module.identity.client_id
}

output "managedIdentityResourceId" {
  value = module.identity.id
}

output "managedIdentityPrincipalId" {
  value = module.identity.principal_id
}

output "webAppName" {
  value = var.bot_app_id == "" ? "" : module.hosting[0].web_app_name
}

output "webAppUrl" {
  value = var.bot_app_id == "" ? "" : module.hosting[0].web_app_url
}

output "botName" {
  value = var.bot_app_id == "" ? "" : module.bot[0].bot_name
}

output "botMessagingEndpoint" {
  value = var.bot_app_id == "" ? "" : local.bot_messaging_endpoint
}
