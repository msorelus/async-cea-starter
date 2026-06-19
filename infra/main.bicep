targetScope = 'resourceGroup'

// ---------------------------------------------------------------------------
// Parameters
// ---------------------------------------------------------------------------

@description('Short workload token used in CAF resource names (lowercase, <= 6 chars).')
param workloadName string

@allowed([
  'dev'
  'test'
  'staging'
  'prod'
])
@description('Environment moniker.')
param environment string = 'dev'

@description('Azure region. Inherits the resource group location by default.')
param location string = resourceGroup().location

@description('Region short code used in resource names.')
param locationCode string = 'eus2'

@description('Resource owner (tag).')
param owner string

@description('Cost center (tag).')
param costCenter string = 'engineering'

@description('Friendly application name (tag).')
param applicationName string = 'async-cea-starter'

@description('Entra app (client) ID for the Azure Bot.')
param botAppId string = ''

@description('Entra app client secret for the Azure Bot. Stored in Key Vault.')
@secure()
param botAppSecret string = ''

@description('Entra tenant ID for the SingleTenant bot.')
param botAppTenantId string = tenant().tenantId

@description('App Service plan SKU.')
param appServiceSkuName string = 'B1'

@description('Blob container name for bot conversation state.')
param stateContainerName string = 'bot-state'

@description('Bot display name shown to users in Teams and M365 Copilot.')
param botDisplayName string = 'Async CEA Starter'

// ---------------------------------------------------------------------------
// Variables
// ---------------------------------------------------------------------------

var tags = {
  Environment: environment
  Owner: owner
  CostCenter: costCenter
  Application: applicationName
}

var suffix = take(uniqueString(resourceGroup().id), 8)
var deployBot = !empty(botAppId)

var names = {
  identity: 'id-${workloadName}-${environment}-${locationCode}-001'
  storage: 'st${workloadName}${environment}${suffix}'
  keyVault: 'kv-${workloadName}-${environment}-${take(suffix, 6)}'
  bot: 'bot-${workloadName}-${environment}-${locationCode}-${take(suffix, 4)}'
  appServicePlan: 'asp-${workloadName}-${environment}-${locationCode}-001'
  webApp: 'app-${workloadName}-${environment}-${suffix}'
  vnet: 'vnet-${workloadName}-${environment}-${locationCode}-001'
  peKeyVault: 'pe-kv-${workloadName}-${environment}-${locationCode}-001'
  peBlob: 'pe-blob-${workloadName}-${environment}-${locationCode}-001'
}

var webAppHostName = '${names.webApp}.azurewebsites.net'
var botMessagingEndpoint = 'https://${webAppHostName}/api/messages'

// ---------------------------------------------------------------------------
// Modules — always deployed
// ---------------------------------------------------------------------------

module identity 'modules/identity.bicep' = {
  name: 'identity'
  params: {
    name: names.identity
    location: location
    tags: tags
  }
}

module storage 'modules/storage.bicep' = {
  name: 'storage'
  params: {
    name: names.storage
    location: location
    tags: tags
    stateContainerName: stateContainerName
    managedIdentityPrincipalId: identity.outputs.principalId
  }
}

module keyvault 'modules/keyvault.bicep' = {
  name: 'keyvault'
  params: {
    name: names.keyVault
    location: location
    tags: tags
    botAppSecret: botAppSecret
    managedIdentityPrincipalId: identity.outputs.principalId
  }
}

module network 'modules/network.bicep' = {
  name: 'network'
  params: {
    vnetName: names.vnet
    location: location
    tags: tags
    keyVaultId: keyvault.outputs.id
    storageAccountId: storage.outputs.id
    keyVaultPrivateEndpointName: names.peKeyVault
    blobPrivateEndpointName: names.peBlob
  }
}

// ---------------------------------------------------------------------------
// Modules — gated on botAppId (bot surface + hosting)
// ---------------------------------------------------------------------------

var botAppSettings = [
  {
    name: 'clientId'
    value: botAppId
  }
  {
    name: 'tenantId'
    value: botAppTenantId
  }
  {
    name: 'clientSecret'
    value: (deployBot && !empty(botAppSecret)) ? '@Microsoft.KeyVault(SecretUri=${keyvault.outputs.botSecretUri})' : ''
  }
  {
    name: 'AZURE_CLIENT_ID'
    value: identity.outputs.clientId
  }
  {
    name: 'AZURE_STORAGE_BLOB_ENDPOINT'
    value: storage.outputs.blobEndpoint
  }
  {
    name: 'STATE_CONTAINER_NAME'
    value: stateContainerName
  }
  {
    name: 'ASYNC_MODE'
    value: 'true'
  }
  {
    name: 'STUB_DELAY_SECONDS'
    value: '30'
  }
  {
    name: 'SCM_DO_BUILD_DURING_DEPLOYMENT'
    value: 'true'
  }
]

module hosting 'modules/hosting.bicep' = if (deployBot) {
  name: 'hosting'
  params: {
    appServicePlanName: names.appServicePlan
    webAppName: names.webApp
    location: location
    tags: tags
    skuName: appServiceSkuName
    managedIdentityResourceId: identity.outputs.id
    appSettings: botAppSettings
    appServiceSubnetId: network.outputs.appServiceSubnetId
  }
}

module bot 'modules/bot.bicep' = if (deployBot) {
  name: 'bot'
  params: {
    name: names.bot
    tags: tags
    displayName: botDisplayName
    endpoint: botMessagingEndpoint
    botAppId: botAppId
    botAppTenantId: botAppTenantId
  }
}

// ---------------------------------------------------------------------------
// Outputs
// ---------------------------------------------------------------------------

output storageBlobEndpoint string = storage.outputs.blobEndpoint
output storageAccountName string = storage.outputs.name
output stateContainerName string = storage.outputs.stateContainerName
output keyVaultName string = keyvault.outputs.name
output managedIdentityClientId string = identity.outputs.clientId
output managedIdentityResourceId string = identity.outputs.id
output managedIdentityPrincipalId string = identity.outputs.principalId
output webAppName string = deployBot ? names.webApp : ''
output webAppUrl string = deployBot ? 'https://${webAppHostName}' : ''
output botName string = deployBot ? names.bot : ''
output botMessagingEndpoint string = deployBot ? botMessagingEndpoint : ''
