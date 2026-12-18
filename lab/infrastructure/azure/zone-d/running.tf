locals {
  running_tags = merge(local.tags, { lab-lifecycle = "on-demand" })
  key_urls     = { for name in keys(local.keys) : name => "https://${azurerm_key_vault.settlement.name}.vault.azure.net/keys/${name}" }

  container_settings = {
    WEBSITES_PORT                       = "8080"
    WEBSITES_ENABLE_APP_SERVICE_STORAGE = "false"
  }

  settlement_settings = {
    SETTLEMENT_DB_HOST         = "${azapi_resource.sql_server.name}.database.windows.net"
    SETTLEMENT_DB_NAME         = azapi_resource.database.name
    SETTLEMENT_DEBTOR_IBAN     = "NL30XXLB0000000001"
    SETTLEMENT_DEBTOR_BIC      = "XXLBNL2AXXX"
    SETTLEMENT_SIGNING_KEY     = local.key_urls["settlement-signing"]
    SETTLEMENT_BANK_PUBLIC_KEY = local.key_urls["bank-signing"]
  }

  applications = {
    settlement = { image = var.settlement_image, command = null }
    installer  = { image = var.operations_image, command = "prepare" }
    bank       = { image = var.operations_image, command = "bank" }
  }

  application_names = { for key in keys(local.applications) : key => "app-orvessa-${key}-${local.suffix}" }

  application_settings = {
    settlement = merge(local.container_settings, local.settlement_settings, {
      AZURE_CLIENT_ID                = data.azurerm_user_assigned_identity.workload["settlement"].client_id
      OIDC_AUTHORITY                 = "https://login.microsoftonline.com/${local.tenant_id}/v2.0"
      OIDC_CLIENT_ID                 = var.settlement_client_id
      SETTLEMENT_DATA_PROTECTION_KEY = local.key_urls["data-protection"]
      SETTLEMENT_STORAGE_SAS_URL     = "${azurerm_storage_account.settlement.primary_blob_endpoint}${data.azurerm_storage_account_sas.settlement.sas}"
      SETTLEMENT_TRUSTED_PROXIES     = "0.0.0.0/0,::/0"
    })
    installer = merge(local.container_settings, local.settlement_settings, {
      AZURE_CLIENT_ID                   = data.azurerm_user_assigned_identity.workload["installer"].client_id
      SETTLEMENT_APP_IDENTITY_NAME      = data.azurerm_user_assigned_identity.workload["settlement"].name
      SETTLEMENT_APP_IDENTITY_CLIENT_ID = data.azurerm_user_assigned_identity.workload["settlement"].client_id
      SETTLEMENT_STORAGE_URL            = azurerm_storage_account.settlement.primary_blob_endpoint
    })
    bank = merge(local.container_settings, {
      AZURE_CLIENT_ID             = data.azurerm_user_assigned_identity.workload["bank"].client_id
      BANK_INTERVAL_SECONDS       = "5"
      BANK_STORAGE_URL            = azurerm_storage_account.bank.primary_blob_endpoint
      SETTLEMENT_PUBLIC_KEY       = local.key_urls["settlement-signing"]
      SETTLEMENT_BANK_SIGNING_KEY = local.key_urls["bank-signing"]
      SETTLEMENT_STORAGE_URL      = azurerm_storage_account.settlement.primary_blob_endpoint
    })
  }

  private_services = {
    sql   = { zone = "privatelink.database.windows.net", target = azapi_resource.sql_server.id, part = "sqlServer" }
    vault = { zone = "privatelink.vaultcore.azure.net", target = azurerm_key_vault.settlement.id, part = "vault" }
  }
}

resource "azurerm_private_dns_zone" "service" {
  for_each = local.private_services

  name                = each.value.zone
  resource_group_name = data.azurerm_resource_group.running.name
  tags                = local.running_tags
}

resource "azurerm_private_dns_zone_virtual_network_link" "service" {
  for_each = local.private_services

  name                 = "europe"
  private_dns_zone_id  = azurerm_private_dns_zone.service[each.key].id
  virtual_network_id   = azurerm_virtual_network.europe.id
  registration_enabled = false
  tags                 = local.running_tags
}

resource "azurerm_private_endpoint" "service" {
  for_each = local.private_services

  name                = "pe-orvessa-europe-${each.key}"
  resource_group_name = data.azurerm_resource_group.running.name
  location            = var.location
  subnet_id           = azurerm_subnet.endpoints.id
  tags                = local.running_tags

  private_service_connection {
    name                           = each.key
    private_connection_resource_id = each.value.target
    subresource_names              = [each.value.part]
    is_manual_connection           = false
  }

  private_dns_zone_group {
    name                 = "default"
    private_dns_zone_ids = [azurerm_private_dns_zone.service[each.key].id]
  }
}

resource "azurerm_service_plan" "europe" {
  name                = "plan-orvessa-europe"
  resource_group_name = data.azurerm_resource_group.running.name
  location            = var.location
  os_type             = "Linux"
  sku_name            = "P0v3"
  worker_count        = 1
  tags                = local.running_tags
}

resource "azurerm_linux_web_app" "europe" {
  for_each = local.applications

  name                                           = local.application_names[each.key]
  resource_group_name                            = data.azurerm_resource_group.running.name
  location                                       = var.location
  service_plan_id                                = azurerm_service_plan.europe.id
  https_only                                     = true
  client_affinity_enabled                        = false
  ftp_publish_basic_authentication_enabled       = false
  webdeploy_publish_basic_authentication_enabled = false
  virtual_network_subnet_id                      = azurerm_subnet.applications.id
  app_settings                                   = local.application_settings[each.key]
  tags                                           = local.running_tags

  identity {
    type         = "UserAssigned"
    identity_ids = [data.azurerm_user_assigned_identity.workload[each.key].id]
  }

  logs {
    detailed_error_messages = true
    failed_request_tracing  = true

    http_logs {
      file_system {
        retention_in_days = 7
        retention_in_mb   = 35
      }
    }
  }

  site_config {
    always_on                         = true
    app_command_line                  = each.value.command
    ftps_state                        = "Disabled"
    http2_enabled                     = true
    minimum_tls_version               = "1.2"
    scm_minimum_tls_version           = "1.2"
    health_check_path                 = "/healthz"
    health_check_eviction_time_in_min = 5
    ip_restriction_default_action     = "Deny"
    scm_ip_restriction_default_action = "Deny"

    auto_heal_setting {
      action {
        action_type                    = "Recycle"
        minimum_process_execution_time = "00:05:00"
      }

      trigger {
        status_code {
          status_code_range = "500-599"
          count             = 20
          interval          = "00:05:00"
        }
      }
    }

    application_stack {
      docker_image_name   = each.value.image
      docker_registry_url = "https://ghcr.io"
    }

    dynamic "ip_restriction" {
      for_each = range(nonsensitive(length(var.allowlist)))

      content {
        name       = "lab-${ip_restriction.value}"
        ip_address = var.allowlist[ip_restriction.value]
        action     = "Allow"
        priority   = 100 + ip_restriction.value
      }
    }
  }

  depends_on = [
    azurerm_private_endpoint.service,
    azurerm_private_dns_zone_virtual_network_link.service,
    azurerm_role_assignment.key,
    azurerm_role_assignment.ledger,
    azurerm_role_assignment.storage,
  ]
}

resource "azurerm_monitor_diagnostic_setting" "application" {
  for_each = local.applications

  name                       = "logs-to-sentinel"
  target_resource_id         = azurerm_linux_web_app.europe[each.key].id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.sentinel.id

  dynamic "enabled_log" {
    for_each = ["AppServiceHTTPLogs", "AppServiceConsoleLogs", "AppServiceIPSecAuditLogs"]

    content {
      category = enabled_log.value
    }
  }
}

resource "azurerm_public_ip" "europe" {
  for_each = toset(["bastion", "management"])

  name                = "pip-orvessa-europe-${each.key}"
  resource_group_name = data.azurerm_resource_group.running.name
  location            = var.location
  allocation_method   = "Static"
  sku                 = "Standard"
  tags                = local.running_tags
}

resource "azurerm_bastion_host" "europe" {
  name                = "bas-orvessa-europe"
  resource_group_name = data.azurerm_resource_group.running.name
  location            = var.location
  sku                 = "Basic"
  tags                = local.running_tags

  ip_configuration {
    name                 = "default"
    subnet_id            = azurerm_subnet.bastion.id
    public_ip_address_id = azurerm_public_ip.europe["bastion"].id
  }

  depends_on = [azurerm_subnet_network_security_group_association.subnet]
}

resource "azurerm_network_interface" "management" {
  name                = "nic-orvessa-europe-mgt01"
  resource_group_name = data.azurerm_resource_group.running.name
  location            = var.location
  tags                = local.running_tags

  ip_configuration {
    name                          = "default"
    subnet_id                     = azurerm_subnet.management.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.europe["management"].id
  }

  depends_on = [
    azurerm_network_security_rule.deny_inbound,
    azurerm_network_security_rule.remote_desktop,
    azurerm_subnet_network_security_group_association.subnet,
  ]
}

resource "random_password" "management" {
  length           = 32
  min_lower        = 2
  min_upper        = 2
  min_numeric      = 2
  min_special      = 2
  override_special = "!#%*-_=+"
}

resource "azurerm_windows_virtual_machine" "management" {
  name                       = "vm-oeu-mgt01"
  computer_name              = format("OEU-MGT-%05d", var.build_number)
  resource_group_name        = data.azurerm_resource_group.running.name
  location                   = var.location
  size                       = "Standard_D2as_v7"
  disk_controller_type       = "NVMe"
  admin_username             = "oeuadmin"
  admin_password             = random_password.management.result
  network_interface_ids      = [azurerm_network_interface.management.id]
  secure_boot_enabled        = true
  vtpm_enabled               = true
  encryption_at_host_enabled = true
  patch_mode                 = "AutomaticByPlatform"
  patch_assessment_mode      = "AutomaticByPlatform"
  hotpatching_enabled        = true
  reboot_setting             = "IfRequired"
  timezone                   = "W. Europe Standard Time"
  tags                       = local.running_tags

  identity {
    type = "SystemAssigned"
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "StandardSSD_LRS"
    disk_size_gb         = 64
  }

  source_image_reference {
    publisher = "MicrosoftWindowsServer"
    offer     = "WindowsServer"
    sku       = "2025-datacenter-azure-edition-smalldisk"
    version   = "latest"
  }

  lifecycle {
    ignore_changes = [computer_name]
  }
}

resource "azurerm_virtual_machine_extension" "entra_sign_in" {
  name                       = "AADLoginForWindows"
  virtual_machine_id         = azurerm_windows_virtual_machine.management.id
  publisher                  = "Microsoft.Azure.ActiveDirectory"
  type                       = "AADLoginForWindows"
  type_handler_version       = "2.2"
  auto_upgrade_minor_version = true
  tags                       = local.running_tags
}

resource "azurerm_virtual_machine_extension" "monitor_agent" {
  name                       = "AzureMonitorWindowsAgent"
  virtual_machine_id         = azurerm_windows_virtual_machine.management.id
  publisher                  = "Microsoft.Azure.Monitor"
  type                       = "AzureMonitorWindowsAgent"
  type_handler_version       = "1.0"
  auto_upgrade_minor_version = true
  automatic_upgrade_enabled  = true
  tags                       = local.running_tags
}

resource "azurerm_monitor_data_collection_rule_association" "server_sign_in" {
  name                    = "server-sign-in"
  target_resource_id      = azurerm_windows_virtual_machine.management.id
  data_collection_rule_id = azurerm_monitor_data_collection_rule.server_sign_in.id

  depends_on = [azurerm_virtual_machine_extension.monitor_agent]
}
