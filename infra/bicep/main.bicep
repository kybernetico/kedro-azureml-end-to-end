targetScope = 'subscription'

@minLength(3)
@maxLength(10)
param prefix string = 'kedroe2e'
param location string = 'westeurope'
param alertEmail string
param budgetAmount int = 25
param clusterVmSize string = 'Standard_DS3_v2'

// utcNow() is only allowed as a parameter default: first day of the current month.
param startDate string = utcNow('yyyy-MM-01T00:00:00Z')

var rgName = 'rg-${prefix}'
// Suffix for globally unique names.
var suffix = take(uniqueString(subscription().id, rgName), 6)

resource rg 'Microsoft.Resources/resourceGroups@2025-04-01' = {
  name: rgName
  location: location
}

module resources 'resources.bicep' = {
  name: 'resources'
  scope: rg
  params: {
    prefix: prefix
    suffix: suffix
    location: location
    alertEmail: alertEmail
    budgetAmount: budgetAmount
    clusterVmSize: clusterVmSize
    startDate: startDate
  }
}

output resourceGroup string = rg.name
output workspace string = resources.outputs.workspace
output computeCluster string = resources.outputs.computeCluster
output applicationInsights string = resources.outputs.applicationInsights
output storageAccount string = resources.outputs.storageAccount
