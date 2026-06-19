@description('App Service plan name.')
param appServicePlanName string

@description('Web App name (globally unique).')
param webAppName string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('App Service plan SKU.')
param skuName string = 'B1'

@description('Resource ID of the user-assigned managed identity to attach.')
param managedIdentityResourceId string

@description('App settings array of { name, value } objects.')
param appSettings array

@description('Resource ID of the delegated subnet for regional VNet integration. Empty disables integration.')
param appServiceSubnetId string = ''

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: appServicePlanName
  location: location
  tags: tags
  sku: {
    name: skuName
  }
  kind: 'linux'
  properties: {
    reserved: true
  }
}

resource webApp 'Microsoft.Web/sites@2024-04-01' = {
  name: webAppName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${managedIdentityResourceId}': {}
    }
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    keyVaultReferenceIdentity: managedIdentityResourceId
    virtualNetworkSubnetId: empty(appServiceSubnetId) ? null : appServiceSubnetId
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      alwaysOn: true
      healthCheckPath: '/healthz'
      vnetRouteAllEnabled: true
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      http20Enabled: true
      appCommandLine: 'python app.py'
      appSettings: appSettings
    }
  }
}

output webAppName string = webApp.name
output defaultHostName string = webApp.properties.defaultHostName
output webAppUrl string = 'https://${webApp.properties.defaultHostName}'
