@minLength(3)
@maxLength(10)
param prefix string
param suffix string
param location string
param alertEmail string
param budgetAmount int
param clusterVmSize string
param startDate string

var compact = '${prefix}${suffix}'

resource budget 'Microsoft.Consumption/budgets@2024-08-01' = {
  name: 'budget-${prefix}'
  properties: {
    category: 'Cost'
    amount: budgetAmount
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: startDate
    }
    notifications: {
      actual_50: {
        enabled: true
        threshold: 50
        thresholdType: 'Actual'
        operator: 'GreaterThanOrEqualTo'
        contactEmails: [alertEmail]
      }
      actual_80: {
        enabled: true
        threshold: 80
        thresholdType: 'Actual'
        operator: 'GreaterThanOrEqualTo'
        contactEmails: [alertEmail]
      }
      actual_100: {
        enabled: true
        threshold: 100
        thresholdType: 'Actual'
        operator: 'GreaterThanOrEqualTo'
        contactEmails: [alertEmail]
      }
      forecast_100: {
        enabled: true
        threshold: 100
        thresholdType: 'Forecasted'
        operator: 'GreaterThanOrEqualTo'
        contactEmails: [alertEmail]
      }
    }
  }
}

resource storage 'Microsoft.Storage/storageAccounts@2025-01-01' = {
  name: 'st${compact}'
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  dependsOn: [budget]
}

resource keyVault 'Microsoft.KeyVault/vaults@2024-11-01' = {
  name: 'kv-${compact}'
  location: location
  properties: {
    tenantId: tenant().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    // Access policies: the ML service manages its own access.
    enableRbacAuthorization: false
    accessPolicies: []
  }
  dependsOn: [budget]
}

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2025-02-01' = {
  name: 'log-${prefix}'
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
  }
  dependsOn: [budget]
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-${prefix}'
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
  }
  dependsOn: [budget]
}

resource registry 'Microsoft.ContainerRegistry/registries@2025-04-01' = {
  name: 'cr${compact}'
  location: location
  sku: {
    name: 'Basic'
  }
  dependsOn: [budget]
}

resource workspace 'Microsoft.MachineLearningServices/workspaces@2025-06-01' = {
  name: 'mlw-${prefix}'
  location: location
  kind: 'Default'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    storageAccount: storage.id
    keyVault: keyVault.id
    applicationInsights: appInsights.id
    containerRegistry: registry.id
    publicNetworkAccess: 'Enabled'
  }
  dependsOn: [budget]
}

resource cluster 'Microsoft.MachineLearningServices/workspaces/computes@2025-06-01' = {
  parent: workspace
  name: 'cpu-cluster'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    computeType: 'AmlCompute'
    properties: {
      vmSize: clusterVmSize
      vmPriority: 'Dedicated'
      enableNodePublicIp: true
      scaleSettings: {
        minNodeCount: 0
        maxNodeCount: 1
        nodeIdleTimeBeforeScaleDown: 'PT120S'
      }
    }
  }
  dependsOn: [budget]
}

output workspace string = workspace.name
output computeCluster string = cluster.name
output applicationInsights string = appInsights.name
output storageAccount string = storage.name
