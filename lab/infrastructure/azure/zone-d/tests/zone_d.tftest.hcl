mock_provider "azurerm" {

  mock_resource "azurerm_virtual_network" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-platform/providers/Microsoft.Network/virtualNetworks/vnet" }
  }

  mock_resource "azurerm_subnet" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-platform/providers/Microsoft.Network/virtualNetworks/vnet/subnets/subnet" }
  }

  mock_resource "azurerm_network_security_group" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-platform/providers/Microsoft.Network/networkSecurityGroups/nsg" }
  }

  mock_resource "azurerm_log_analytics_workspace" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-platform/providers/Microsoft.OperationalInsights/workspaces/log" }
  }

  mock_resource "azurerm_storage_account" {
    defaults = {
      id                        = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-platform/providers/Microsoft.Storage/storageAccounts/storvessaeu"
      primary_blob_endpoint     = "https://storvessaeu.blob.core.windows.net/"
      primary_connection_string = "DefaultEndpointsProtocol=https;AccountName=storvessaeu;AccountKey=bW9jaw==;EndpointSuffix=core.windows.net"
    }
  }

  mock_resource "azurerm_storage_container" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-platform/providers/Microsoft.Storage/storageAccounts/storvessaeu/blobServices/default/containers/payments" }
  }

  mock_resource "azurerm_monitor_data_collection_rule" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-platform/providers/Microsoft.Insights/dataCollectionRules/dcr" }
  }

  mock_resource "azurerm_key_vault" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-platform/providers/Microsoft.KeyVault/vaults/kv" }
  }

  mock_resource "azurerm_private_dns_zone" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-running/providers/Microsoft.Network/privateDnsZones/zone" }
  }

  mock_resource "azurerm_service_plan" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-running/providers/Microsoft.Web/serverFarms/plan" }
  }

  mock_resource "azurerm_linux_web_app" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-running/providers/Microsoft.Web/sites/app" }
  }

  mock_resource "azurerm_public_ip" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-running/providers/Microsoft.Network/publicIPAddresses/pip" }
  }

  mock_resource "azurerm_network_interface" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-running/providers/Microsoft.Network/networkInterfaces/nic" }
  }

  mock_resource "azurerm_windows_virtual_machine" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-running/providers/Microsoft.Compute/virtualMachines/vm" }
  }

  mock_data "azurerm_subscription" {
    defaults = {
      id        = "/subscriptions/11111111-1111-1111-1111-111111111111"
      tenant_id = "22222222-2222-2222-2222-222222222222"
    }
  }

  mock_data "azurerm_resource_group" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg" }
  }

  mock_data "azurerm_user_assigned_identity" {
    defaults = {
      id           = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg/providers/Microsoft.ManagedIdentity/userAssignedIdentities/id"
      client_id    = "33333333-3333-3333-3333-333333333333"
      principal_id = "44444444-4444-4444-4444-444444444444"
    }
  }

  mock_data "azurerm_storage_account_sas" {
    defaults = { sas = "?sv=mock&sig=mock" }
  }
}

override_resource {
  target = azurerm_subnet.bastion
  values = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-platform/providers/Microsoft.Network/virtualNetworks/vnet/subnets/AzureBastionSubnet" }
}

mock_provider "azapi" {

  mock_resource "azapi_resource" {
    defaults = { id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg/providers/Microsoft.Sql/servers/sql" }
  }
}


variables {
  subscription_id      = "11111111-1111-1111-1111-111111111111"
  allowlist            = ["203.0.113.10/32", "203.0.113.11/32"]
  enabled_variants     = []
  settlement_image     = "example/settlement@sha256:0000000000000000000000000000000000000000000000000000000000000000"
  operations_image     = "example/operations@sha256:0000000000000000000000000000000000000000000000000000000000000000"
  settlement_client_id = "55555555-5555-5555-5555-555555555555"
  build_number         = 42
}

run "sc72_storage_key_access_and_a_five_year_token_in_the_configuration" {
  command = apply

  assert {
    condition     = azurerm_storage_account.settlement.shared_access_key_enabled
    error_message = "SC-72 needs shared key access."
  }

  assert {
    condition     = time_offset.storage_token.offset_years == 5 && data.azurerm_storage_account_sas.settlement.permissions[0].delete && data.azurerm_storage_account_sas.settlement.permissions[0].write
    error_message = "SC-72 needs a long-lived token with full rights."
  }

  assert {
    condition     = nonsensitive(strcontains(local.application_settings["settlement"]["SETTLEMENT_STORAGE_SAS_URL"], "?sv="))
    error_message = "SC-72 needs the token in the application settings."
  }

  assert {
    condition     = alltrue([for key in ["installer", "bank"] : !contains(nonsensitive(keys(local.application_settings[key])), "SETTLEMENT_STORAGE_SAS_URL")])
    error_message = "Only the settlement service carries the token; the others use their identity."
  }

  assert {
    condition     = azurerm_storage_account.settlement.network_rules[0].default_action == "Deny" && !azurerm_storage_account.settlement.allow_nested_items_to_be_public
    error_message = "The token must be unusable outside the allowlist."
  }
}

run "sc74_drawn" {
  command = apply

  variables {
    enabled_variants = ["SC-74"]
  }

  assert {
    condition     = nonsensitive(toset(azurerm_network_security_rule.remote_desktop.source_address_prefixes) == toset(["203.0.113.10/32", "203.0.113.11/32"]))
    error_message = "When drawn, remote desktop must be open to every allowlisted address and nothing wider."
  }
}

run "sc74_not_drawn" {
  command = apply

  assert {
    condition     = nonsensitive(toset(azurerm_network_security_rule.remote_desktop.source_address_prefixes) == toset(["10.40.0.0/26"]))
    error_message = "When not drawn, remote desktop must be reachable only through Azure Bastion."
  }

  assert {
    condition     = azurerm_network_security_rule.remote_desktop.name == "remote-desktop-in" && azurerm_windows_virtual_machine.management.size == "Standard_D2as_v7"
    error_message = "The rule and the machine exist whatever the draw says."
  }
}

run "sc75_activity_logs_reach_sentinel" {
  command = apply

  assert {
    condition     = length(azurerm_monitor_diagnostic_setting.subscription_activity.enabled_log) == 8
    error_message = "Every Azure activity log category must reach Sentinel."
  }
}

run "the_banks_record_is_out_of_reach_of_the_token" {
  command = apply

  assert {
    condition     = !azurerm_storage_account.bank.shared_access_key_enabled && azurerm_storage_account.bank.network_rules[0].default_action == "Deny" && length(coalesce(azurerm_storage_account.bank.network_rules[0].ip_rules, [])) == 0
    error_message = "Only the bank's own identity, from the application subnet, may reach its record."
  }
}

run "nothing_is_open_to_the_internet" {
  command = apply

  assert {
    condition     = alltrue([for app in azurerm_linux_web_app.europe : app.site_config[0].ip_restriction_default_action == "Deny" && app.site_config[0].scm_ip_restriction_default_action == "Deny" && app.https_only])
    error_message = "Every application refuses addresses outside the allowlist and plain HTTP."
  }

  assert {
    condition     = !azurerm_key_vault.settlement.public_network_access_enabled && azapi_resource.sql_server.body.properties.publicNetworkAccess == "Disabled"
    error_message = "The vault and the database have private addresses only."
  }

  assert {
    condition     = azapi_resource.sql_server.body.properties.administrators.azureADOnlyAuthentication
    error_message = "The database accepts directory identities only."
  }
}

run "everything_charged_by_the_hour_is_in_the_group_that_is_emptied" {
  command = apply

  assert {
    condition = alltrue(concat(
      [for app in azurerm_linux_web_app.europe : app.tags["lab-lifecycle"] == "on-demand"],
      [for ip in azurerm_public_ip.europe : ip.tags["lab-lifecycle"] == "on-demand"],
      [for endpoint in azurerm_private_endpoint.service : endpoint.tags["lab-lifecycle"] == "on-demand"],
      [azurerm_service_plan.europe.tags["lab-lifecycle"] == "on-demand", azurerm_bastion_host.europe.tags["lab-lifecycle"] == "on-demand",
      azurerm_windows_virtual_machine.management.tags["lab-lifecycle"] == "on-demand"],
    ))
    error_message = "Hourly resources belong to the running resource group."
  }

  assert {
    condition     = azapi_resource.database.body.properties.useFreeLimit && azapi_resource.database.body.properties.freeLimitExhaustionBehavior == "AutoPause"
    error_message = "The database must pause instead of charging."
  }

  assert {
    condition     = azapi_resource.database.body.properties.autoPauseDelay == 60
    error_message = "The free offer accepts only its own pause delay of 60 minutes."
  }
}

run "a_rebuilt_management_server_gets_a_new_name" {
  command = apply

  assert {
    condition     = azurerm_windows_virtual_machine.management.computer_name == "OEU-MGT-00042" && azurerm_windows_virtual_machine.management.name == "vm-oeu-mgt01"
    error_message = "The server needs a name Entra ID has not seen, or it cannot join again."
  }
}

run "the_whole_internet_is_refused" {
  command = plan

  variables {
    allowlist = ["0.0.0.0/0"]
  }

  expect_failures = [var.allowlist]
}

run "a_range_is_refused" {
  command = plan

  variables {
    allowlist = ["203.0.113.0/24"]
  }

  expect_failures = [var.allowlist]
}

run "an_unpinned_image_is_refused" {
  command = plan

  variables {
    settlement_image = "example/settlement:latest"
  }

  expect_failures = [var.settlement_image]
}

run "the_management_server_sends_its_sign_ins_to_sentinel" {
  command = plan

  assert {
    condition     = one(one(azurerm_monitor_data_collection_rule.server_sign_in.data_sources).windows_event_log).streams == tolist(["Microsoft-SecurityEvent"]) && length(regexall("EventID=4624 or EventID=4625", one(one(azurerm_monitor_data_collection_rule.server_sign_in.data_sources).windows_event_log).x_path_queries[0])) == 1
    error_message = "Successful and failed sign-ins on the management server are collected as security events."
  }

  assert {
    condition     = azurerm_virtual_machine_extension.monitor_agent.publisher == "Microsoft.Azure.Monitor" && azurerm_monitor_data_collection_rule_association.server_sign_in.data_collection_rule_id == azurerm_monitor_data_collection_rule.server_sign_in.id
    error_message = "The Azure Monitor agent sends the server's events through the rule."
  }
}

run "sc97_the_keys_never_expire_and_never_rotate" {
  command = plan

  assert {
    condition     = alltrue([for key in azapi_resource.key : !contains(keys(key.body), "rotationPolicy") && !contains(keys(key.body.properties), "attributes")])
    error_message = "SC-97: the signing and data protection keys have no expiry date and no rotation policy."
  }
}
