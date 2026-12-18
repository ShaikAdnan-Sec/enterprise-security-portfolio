data "azurerm_subscription" "current" {}

data "azurerm_resource_group" "platform" {
  name = var.platform_resource_group
}

data "azurerm_resource_group" "running" {
  name = var.running_resource_group
}

data "azurerm_user_assigned_identity" "workload" {
  for_each = toset(["settlement", "installer", "bank"])

  name                = "id-orvessa-${each.key}"
  resource_group_name = data.azurerm_resource_group.platform.name
}

locals {
  suffix    = substr(sha256(var.subscription_id), 0, 8)
  tenant_id = data.azurerm_subscription.current.tenant_id

  tags = {
    lab-zone    = "d"
    lab-phase   = "1"
    lab-stack   = "azure-zone-d"
    lab-managed = "terraform"
  }

  keys = {
    settlement-signing = ["sign", "verify"]
    bank-signing       = ["sign", "verify"]
    data-protection    = ["wrapKey", "unwrapKey"]
  }

  key_access = {
    settlement-signs           = { key = "settlement-signing", identity = "settlement", role = "Key Vault Crypto User" }
    settlement-protects        = { key = "data-protection", identity = "settlement", role = "Key Vault Crypto User" }
    settlement-checks-the-bank = { key = "bank-signing", identity = "settlement", role = "Key Vault Reader" }
    installer-signs-history    = { key = "settlement-signing", identity = "installer", role = "Key Vault Crypto User" }
    installer-checks-the-bank  = { key = "bank-signing", identity = "installer", role = "Key Vault Reader" }
    bank-signs                 = { key = "bank-signing", identity = "bank", role = "Key Vault Crypto User" }
    bank-checks-settlement     = { key = "settlement-signing", identity = "bank", role = "Key Vault Reader" }
  }
}

resource "azurerm_log_analytics_workspace" "sentinel" {
  name                         = "log-orvessa-europe"
  resource_group_name          = data.azurerm_resource_group.platform.name
  location                     = var.location
  sku                          = "PerGB2018"
  retention_in_days            = 90
  daily_quota_gb               = var.daily_ingestion_gb
  local_authentication_enabled = false
  tags                         = local.tags
}

resource "azurerm_sentinel_log_analytics_workspace_onboarding" "europe" {
  workspace_id = azurerm_log_analytics_workspace.sentinel.id
}

resource "azurerm_monitor_diagnostic_setting" "subscription_activity" {
  name                       = "activity-to-sentinel"
  target_resource_id         = data.azurerm_subscription.current.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.sentinel.id

  dynamic "enabled_log" {
    for_each = ["Administrative", "Security", "ServiceHealth", "Alert", "Recommendation", "Policy", "Autoscale", "ResourceHealth"]

    content {
      category = enabled_log.value
    }
  }
}

resource "azurerm_storage_account" "settlement" {
  name                            = "storvessaeu${local.suffix}"
  resource_group_name             = data.azurerm_resource_group.platform.name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  account_kind                    = "StorageV2"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  shared_access_key_enabled       = true
  allow_nested_items_to_be_public = false
  local_user_enabled              = false
  tags                            = local.tags

  blob_properties {
    versioning_enabled = true

    delete_retention_policy {
      days = 7
    }

    container_delete_retention_policy {
      days = 7
    }
  }

  network_rules {
    default_action             = "Deny"
    bypass                     = ["AzureServices"]
    ip_rules                   = [for cidr in var.allowlist : trimsuffix(cidr, "/32")]
    virtual_network_subnet_ids = [azurerm_subnet.applications.id]
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_storage_container" "settlement" {
  for_each = toset(["captures", "payments", "bank-status", "onboarding"])

  name                  = each.key
  storage_account_id    = azurerm_storage_account.settlement.id
  container_access_type = "private"

  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_storage_account" "bank" {
  name                            = "stbankeu${local.suffix}"
  resource_group_name             = data.azurerm_resource_group.platform.name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  account_kind                    = "StorageV2"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  shared_access_key_enabled       = false
  allow_nested_items_to_be_public = false
  local_user_enabled              = false
  tags                            = merge(local.tags, { purpose = "The simulated bank's own record of executed files" })

  blob_properties {
    delete_retention_policy {
      days = 7
    }

    container_delete_retention_policy {
      days = 7
    }
  }

  network_rules {
    default_action             = "Deny"
    bypass                     = ["None"]
    virtual_network_subnet_ids = [azurerm_subnet.applications.id]
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_storage_container" "ledger" {
  name                  = "ledger"
  storage_account_id    = azurerm_storage_account.bank.id
  container_access_type = "private"

  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_role_assignment" "ledger" {
  scope                = azurerm_storage_account.bank.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_user_assigned_identity.workload["bank"].principal_id
  principal_type       = "ServicePrincipal"
}

resource "time_offset" "storage_token" {
  offset_years = 5
}

data "azurerm_storage_account_sas" "settlement" {
  connection_string = azurerm_storage_account.settlement.primary_connection_string
  https_only        = true
  start             = time_offset.storage_token.base_rfc3339
  expiry            = time_offset.storage_token.rfc3339

  resource_types {
    service   = true
    container = true
    object    = true
  }

  services {
    blob  = true
    queue = false
    table = false
    file  = false
  }

  permissions {
    read    = true
    write   = true
    delete  = true
    list    = true
    add     = true
    create  = true
    update  = false
    process = false
    tag     = false
    filter  = false
  }
}

resource "azurerm_role_assignment" "storage" {
  for_each = toset(["installer"])

  scope                = azurerm_storage_account.settlement.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_user_assigned_identity.workload[each.key].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "bank_files" {
  for_each = {
    payments    = "Storage Blob Data Reader"
    bank-status = "Storage Blob Data Contributor"
  }

  scope                = azurerm_storage_container.settlement[each.key].id
  role_definition_name = each.value
  principal_id         = data.azurerm_user_assigned_identity.workload["bank"].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_key_vault" "settlement" {
  name                          = "kv-orvessa-eu-${local.suffix}"
  resource_group_name           = data.azurerm_resource_group.platform.name
  location                      = var.location
  tenant_id                     = local.tenant_id
  sku_name                      = "standard"
  rbac_authorization_enabled    = true
  purge_protection_enabled      = true
  soft_delete_retention_days    = 7
  public_network_access_enabled = false
  tags                          = local.tags

  network_acls {
    default_action = "Deny"
    bypass         = "AzureServices"
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "azapi_resource" "key" {
  for_each = local.keys

  type      = "Microsoft.KeyVault/vaults/keys@2023-07-01"
  name      = each.key
  parent_id = azurerm_key_vault.settlement.id

  body = {
    properties = {
      kty     = "RSA"
      keySize = 3072
      keyOps  = each.value
    }
  }

  lifecycle {
    ignore_changes = [body]
  }
}

resource "azurerm_role_assignment" "key" {
  for_each = local.key_access

  scope                = azapi_resource.key[each.value.key].id
  role_definition_name = each.value.role
  principal_id         = data.azurerm_user_assigned_identity.workload[each.value.identity].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azapi_resource" "sql_server" {
  type      = "Microsoft.Sql/servers@2023-08-01"
  name      = "sql-orvessa-europe-${local.suffix}"
  parent_id = data.azurerm_resource_group.platform.id
  location  = var.location
  tags      = local.tags

  body = {
    properties = {
      version                       = "12.0"
      minimalTlsVersion             = "1.2"
      publicNetworkAccess           = "Disabled"
      restrictOutboundNetworkAccess = "Enabled"
      administrators = {
        administratorType         = "ActiveDirectory"
        azureADOnlyAuthentication = true
        principalType             = "Application"
        login                     = data.azurerm_user_assigned_identity.workload["installer"].name
        sid                       = data.azurerm_user_assigned_identity.workload["installer"].client_id
        tenantId                  = local.tenant_id
      }
    }
  }
}

resource "azapi_resource" "database" {
  type      = "Microsoft.Sql/servers/databases@2023-08-01"
  name      = "settlement"
  parent_id = azapi_resource.sql_server.id
  location  = var.location
  tags      = local.tags

  body = {
    sku = {
      name     = "GP_S_Gen5"
      tier     = "GeneralPurpose"
      family   = "Gen5"
      capacity = 2
    }
    properties = {
      autoPauseDelay                   = 60
      minCapacity                      = 0.5
      maxSizeBytes                     = 34359738368
      requestedBackupStorageRedundancy = "Local"
      useFreeLimit                     = true
      freeLimitExhaustionBehavior      = "AutoPause"
    }
  }
}

resource "azapi_update_resource" "database_auditing" {
  type      = "Microsoft.Sql/servers/auditingSettings@2023-08-01"
  name      = "default"
  parent_id = azapi_resource.sql_server.id

  body = {
    properties = {
      state                       = "Enabled"
      isAzureMonitorTargetEnabled = true
      auditActionsAndGroups = [
        "SUCCESSFUL_DATABASE_AUTHENTICATION_GROUP",
        "FAILED_DATABASE_AUTHENTICATION_GROUP",
        "DATABASE_PERMISSION_CHANGE_GROUP",
        "SCHEMA_OBJECT_PERMISSION_CHANGE_GROUP",
      ]
    }
  }
}

resource "azurerm_monitor_diagnostic_setting" "database_audit" {
  name                       = "audit-to-sentinel"
  target_resource_id         = "${azapi_resource.sql_server.id}/databases/master"
  log_analytics_workspace_id = azurerm_log_analytics_workspace.sentinel.id

  enabled_log {
    category = "SQLSecurityAuditEvents"
  }

  depends_on = [azapi_resource.database, azapi_update_resource.database_auditing]
}

resource "azurerm_monitor_data_collection_rule" "server_sign_in" {
  name                = "dcr-orvessa-europe-server-sign-in"
  resource_group_name = data.azurerm_resource_group.platform.name
  location            = var.location
  kind                = "Windows"
  tags                = local.tags

  destinations {
    log_analytics {
      name                  = "sentinel"
      workspace_resource_id = azurerm_log_analytics_workspace.sentinel.id
    }
  }

  data_flow {
    streams      = ["Microsoft-SecurityEvent"]
    destinations = ["sentinel"]
  }

  data_sources {
    windows_event_log {
      name           = "sign-in-and-privilege"
      streams        = ["Microsoft-SecurityEvent"]
      x_path_queries = ["Security!*[System[(EventID=4624 or EventID=4625 or EventID=4634 or EventID=4647 or EventID=4648 or EventID=4672 or EventID=4720 or EventID=4732 or EventID=4740)]]"]
    }
  }

  depends_on = [azurerm_sentinel_log_analytics_workspace_onboarding.europe]
}

resource "azurerm_monitor_diagnostic_setting" "key_vault" {
  name                       = "audit-to-sentinel"
  target_resource_id         = azurerm_key_vault.settlement.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.sentinel.id

  enabled_log {
    category = "AuditEvent"
  }
}

resource "azurerm_monitor_diagnostic_setting" "storage" {
  name                       = "blob-to-sentinel"
  target_resource_id         = "${azurerm_storage_account.settlement.id}/blobServices/default"
  log_analytics_workspace_id = azurerm_log_analytics_workspace.sentinel.id

  dynamic "enabled_log" {
    for_each = ["StorageRead", "StorageWrite", "StorageDelete"]

    content {
      category = enabled_log.value
    }
  }
}
