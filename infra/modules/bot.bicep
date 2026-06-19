@description('Azure Bot resource name.')
param name string

@description('Bot resources are global.')
param location string = 'global'

@description('Resource tags.')
param tags object

@description('Bot display name shown to users.')
param displayName string

@description('Messaging endpoint (https, ends with /api/messages).')
param endpoint string

@description('Entra app (client) ID backing the bot.')
param botAppId string

@description('Entra tenant ID (for SingleTenant bots).')
param botAppTenantId string

resource bot 'Microsoft.BotService/botServices@2022-09-15' = {
  name: name
  location: location
  tags: tags
  kind: 'azurebot'
  sku: {
    name: 'F0'
  }
  properties: {
    displayName: displayName
    endpoint: endpoint
    msaAppId: botAppId
    msaAppType: 'SingleTenant'
    msaAppTenantId: botAppTenantId
  }
}

resource teamsChannel 'Microsoft.BotService/botServices/channels@2022-09-15' = {
  parent: bot
  name: 'MsTeamsChannel'
  location: location
  properties: {
    channelName: 'MsTeamsChannel'
    properties: {
      isEnabled: true
    }
  }
}

resource m365ExtensionsChannel 'Microsoft.BotService/botServices/channels@2022-09-15' = {
  parent: bot
  name: 'M365Extensions'
  location: location
  properties: {
    channelName: 'M365Extensions'
    properties: {}
  }
}

output botName string = bot.name
output botAppId string = botAppId
