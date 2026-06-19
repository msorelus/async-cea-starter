@description('Key Vault name (3-24 chars, globally unique).')
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Entra tenant ID.')
param tenantId string = tenant().tenantId

@description('Bot Entra app client secret. When empty, no secret is created (infra-only stage).')
@secure()
param botAppSecret string = ''

@description('Principal ID of the workload managed identity granted secret read access.')
param managedIdentityPrincipalId string

var secretsUserRoleId = '4633458b-17de-408a-b874-0445c86b69e6' // Key Vault Secrets User
var hasSecret = !empty(botAppSecret)

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    tenantId: tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    // Enabled so the deployment can seed the bot secret; deploy.sh disables
    // public access post-deploy (bot then reaches the vault via private endpoint).
    publicNetworkAccess: 'Enabled'
  }
}

resource botSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (hasSecret) {
  parent: vault
  name: 'BotAppSecret'
  properties: {
    value: botAppSecret
  }
}

resource secretsUserAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vault.id, managedIdentityPrincipalId, secretsUserRoleId)
  scope: vault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', secretsUserRoleId)
    principalId: managedIdentityPrincipalId
    principalType: 'ServicePrincipal'
  }
}

output name string = vault.name
output id string = vault.id
output uri string = vault.properties.vaultUri
// botSecret is only deployed when a secret is supplied; the ternary guards the access.
#disable-next-line BCP318
output botSecretUri string = hasSecret ? botSecret.properties.secretUri : ''
