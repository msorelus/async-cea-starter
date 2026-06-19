using './main.bicep'

// ---------------------------------------------------------------------------
// Fill in YOUR values before deploying.
// ---------------------------------------------------------------------------

param workloadName = '<your-workload-name>'   // e.g. 'cea'
param environment = 'dev'
param locationCode = '<your-region-code>'      // e.g. 'eus2'
param owner = '<your-alias>'
param costCenter = '<your-cost-center>'
param applicationName = 'async-cea-starter'

param appServiceSkuName = 'B1'
param stateContainerName = 'bot-state'
param botDisplayName = 'Async CEA Starter'

// Bot Entra app — injected at deploy time by scripts/deploy.sh.
// Leave empty here so a bare `az deployment group create` runs infra only.
param botAppId = ''
param botAppSecret = ''
