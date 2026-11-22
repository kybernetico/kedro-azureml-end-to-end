data "azurerm_client_config" "current" {}

# Suffix for globally unique names.
resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

locals {
  compact = "${var.prefix}${random_string.suffix.result}"
}

resource "azurerm_resource_group" "this" {
  name     = "rg-${var.prefix}"
  location = var.location
}

resource "azurerm_consumption_budget_resource_group" "this" {
  name              = "budget-${var.prefix}"
  resource_group_id = azurerm_resource_group.this.id
  amount            = var.budget_amount
  time_grain        = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01'T'00:00:00'Z'", timestamp())
  }

  dynamic "notification" {
    for_each = {
      actual_50    = { threshold = 50, type = "Actual" }
      actual_80    = { threshold = 80, type = "Actual" }
      actual_100   = { threshold = 100, type = "Actual" }
      forecast_100 = { threshold = 100, type = "Forecasted" }
    }
    content {
      enabled        = true
      threshold      = notification.value.threshold
      threshold_type = notification.value.type
      operator       = "GreaterThanOrEqualTo"
      contact_emails = [var.alert_email]
    }
  }

  lifecycle {
    # timestamp() changes on every run; the start date only matters at creation.
    ignore_changes = [time_period]
  }
}

resource "azurerm_storage_account" "this" {
  name                     = "st${local.compact}"
  resource_group_name      = azurerm_resource_group.this.name
  location                 = azurerm_resource_group.this.location
  account_tier             = "Standard"
  account_replication_type = "LRS"

  depends_on = [azurerm_consumption_budget_resource_group.this]
}

resource "azurerm_key_vault" "this" {
  name                = "kv-${local.compact}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  tenant_id           = data.azurerm_client_config.current.tenant_id
  sku_name            = "standard"

  # Required since azurerm 5. Access policies: the ML service manages its own access.
  rbac_authorization_enabled = false

  depends_on = [azurerm_consumption_budget_resource_group.this]
}

resource "azurerm_log_analytics_workspace" "this" {
  name                = "log-${var.prefix}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  sku                 = "PerGB2018"

  depends_on = [azurerm_consumption_budget_resource_group.this]
}

resource "azurerm_application_insights" "this" {
  name                = "appi-${var.prefix}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  workspace_id        = azurerm_log_analytics_workspace.this.id
  application_type    = "web"

  depends_on = [azurerm_consumption_budget_resource_group.this]
}

resource "azurerm_container_registry" "this" {
  name                = "cr${local.compact}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  sku                 = "Basic"

  depends_on = [azurerm_consumption_budget_resource_group.this]
}

resource "azurerm_machine_learning_workspace" "this" {
  name                          = "mlw-${var.prefix}"
  resource_group_name           = azurerm_resource_group.this.name
  location                      = azurerm_resource_group.this.location
  storage_account_id            = azurerm_storage_account.this.id
  key_vault_id                  = azurerm_key_vault.this.id
  application_insights_id       = azurerm_application_insights.this.id
  container_registry_id         = azurerm_container_registry.this.id
  public_network_access_enabled = true

  identity {
    type = "SystemAssigned"
  }

  depends_on = [azurerm_consumption_budget_resource_group.this]
}

resource "azurerm_machine_learning_compute_cluster" "this" {
  name                          = "cpu-cluster"
  location                      = azurerm_resource_group.this.location
  machine_learning_workspace_id = azurerm_machine_learning_workspace.this.id
  vm_size                       = var.cluster_vm_size
  vm_priority                   = "Dedicated"
  node_public_ip_enabled        = true

  scale_settings {
    min_node_count                       = 0
    max_node_count                       = 1
    scale_down_nodes_after_idle_duration = "PT120S"
  }

  identity {
    type = "SystemAssigned"
  }

  depends_on = [azurerm_consumption_budget_resource_group.this]
}
