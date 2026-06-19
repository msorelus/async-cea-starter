// ---------------------------------------------------------------------------
// Private networking for the bot's PaaS dependencies.
//
// Provides the durable, baseline-compliant path so the bot keeps working when
// Key Vault and Storage have public network access disabled (enforced by the
// tenant security baseline):
//   App Service --(regional VNet integration, snet-appsvc)--> VNet
//                --(snet-pe + private DNS)--> private endpoints --> KV / Blob
//
// Reference: App Service Key Vault references resolve a network-restricted vault
// through VNet integration when vnetRouteAllEnabled=true and the private DNS
// zone is linked (set on the web app in hosting.bicep).
// ---------------------------------------------------------------------------

@description('Virtual network name.')
param vnetName string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Resource ID of the Key Vault to expose via a private endpoint.')
param keyVaultId string

@description('Resource ID of the Storage account to expose via a blob private endpoint.')
param storageAccountId string

@description('Name of the Key Vault private endpoint.')
param keyVaultPrivateEndpointName string

@description('Name of the Storage (blob) private endpoint.')
param blobPrivateEndpointName string

@description('VNet address space.')
param addressPrefix string = '10.40.0.0/16'

@description('App Service (regional VNet integration) subnet prefix.')
param appServiceSubnetPrefix string = '10.40.1.0/24'

@description('Private endpoint subnet prefix.')
param privateEndpointSubnetPrefix string = '10.40.2.0/24'

var appServiceSubnetName = 'snet-appsvc'
var privateEndpointSubnetName = 'snet-pe'
var vaultDnsZoneName = 'privatelink.vaultcore.azure.net'
var blobDnsZoneName = 'privatelink.blob.core.windows.net'

resource vnet 'Microsoft.Network/virtualNetworks@2023-11-01' = {
  name: vnetName
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        addressPrefix
      ]
    }
    subnets: [
      {
        name: appServiceSubnetName
        properties: {
          addressPrefix: appServiceSubnetPrefix
          delegations: [
            {
              name: 'webapp-delegation'
              properties: {
                serviceName: 'Microsoft.Web/serverFarms'
              }
            }
          ]
        }
      }
      {
        name: privateEndpointSubnetName
        properties: {
          addressPrefix: privateEndpointSubnetPrefix
          privateEndpointNetworkPolicies: 'Disabled'
        }
      }
    ]
  }
}

// Subnet IDs are derived from the VNet (which owns the inline subnet defs); the
// vnet.id reference creates the dependency so subnets exist before consumers.
var appServiceSubnetId = '${vnet.id}/subnets/${appServiceSubnetName}'
var privateEndpointSubnetId = '${vnet.id}/subnets/${privateEndpointSubnetName}'

resource vaultZone 'Microsoft.Network/privateDnsZones@2020-06-01' = {
  name: vaultDnsZoneName
  location: 'global'
  tags: tags
}

resource blobZone 'Microsoft.Network/privateDnsZones@2020-06-01' = {
  name: blobDnsZoneName
  location: 'global'
  tags: tags
}

resource vaultZoneLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2020-06-01' = {
  parent: vaultZone
  name: 'link-${vnetName}'
  location: 'global'
  properties: {
    registrationEnabled: false
    virtualNetwork: {
      id: vnet.id
    }
  }
}

resource blobZoneLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2020-06-01' = {
  parent: blobZone
  name: 'link-${vnetName}'
  location: 'global'
  properties: {
    registrationEnabled: false
    virtualNetwork: {
      id: vnet.id
    }
  }
}

resource keyVaultPrivateEndpoint 'Microsoft.Network/privateEndpoints@2023-11-01' = {
  name: keyVaultPrivateEndpointName
  location: location
  tags: tags
  properties: {
    subnet: {
      id: privateEndpointSubnetId
    }
    privateLinkServiceConnections: [
      {
        name: 'pe-kv-conn'
        properties: {
          privateLinkServiceId: keyVaultId
          groupIds: [
            'vault'
          ]
        }
      }
    ]
  }
}

resource keyVaultPrivateDnsZoneGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2023-11-01' = {
  parent: keyVaultPrivateEndpoint
  name: 'zg-kv'
  properties: {
    privateDnsZoneConfigs: [
      {
        name: 'vault'
        properties: {
          privateDnsZoneId: vaultZone.id
        }
      }
    ]
  }
}

resource blobPrivateEndpoint 'Microsoft.Network/privateEndpoints@2023-11-01' = {
  name: blobPrivateEndpointName
  location: location
  tags: tags
  properties: {
    subnet: {
      id: privateEndpointSubnetId
    }
    privateLinkServiceConnections: [
      {
        name: 'pe-blob-conn'
        properties: {
          privateLinkServiceId: storageAccountId
          groupIds: [
            'blob'
          ]
        }
      }
    ]
  }
}

resource blobPrivateDnsZoneGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2023-11-01' = {
  parent: blobPrivateEndpoint
  name: 'zg-blob'
  properties: {
    privateDnsZoneConfigs: [
      {
        name: 'blob'
        properties: {
          privateDnsZoneId: blobZone.id
        }
      }
    ]
  }
}

output vnetName string = vnet.name
output appServiceSubnetId string = appServiceSubnetId
