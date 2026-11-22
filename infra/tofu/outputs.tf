output "resource_group" {
  value = azurerm_resource_group.this.name
}

output "workspace" {
  value = azurerm_machine_learning_workspace.this.name
}

output "compute_cluster" {
  value = azurerm_machine_learning_compute_cluster.this.name
}

output "application_insights" {
  value = azurerm_application_insights.this.name
}

output "storage_account" {
  value = azurerm_storage_account.this.name
}
