locals {
  subnets = {
    bastion      = "10.40.0.0/26"
    management   = "10.40.1.0/27"
    endpoints    = "10.40.2.0/27"
    applications = "10.40.3.0/27"
  }

  remote_desktop_sources = contains(var.enabled_variants, "SC-74") ? var.allowlist : [local.subnets.bastion]

  bastion_rules = {
    gateway-manager-in = { priority = 110, direction = "Inbound", protocol = "Tcp", source = "GatewayManager", destination = "*", ports = ["443"] }
    load-balancer-in   = { priority = 120, direction = "Inbound", protocol = "Tcp", source = "AzureLoadBalancer", destination = "*", ports = ["443"] }
    data-plane-in      = { priority = 130, direction = "Inbound", protocol = "*", source = "VirtualNetwork", destination = "VirtualNetwork", ports = ["8080", "5701"] }
    remote-desktop-out = { priority = 100, direction = "Outbound", protocol = "*", source = "*", destination = "VirtualNetwork", ports = ["22", "3389"] }
    azure-out          = { priority = 110, direction = "Outbound", protocol = "Tcp", source = "*", destination = "AzureCloud", ports = ["443"] }
    data-plane-out     = { priority = 120, direction = "Outbound", protocol = "*", source = "VirtualNetwork", destination = "VirtualNetwork", ports = ["8080", "5701"] }
    session-out        = { priority = 130, direction = "Outbound", protocol = "*", source = "*", destination = "Internet", ports = ["80"] }
  }
}

resource "azurerm_virtual_network" "europe" {
  name                = "vnet-orvessa-europe"
  resource_group_name = data.azurerm_resource_group.platform.name
  location            = var.location
  address_space       = ["10.40.0.0/16"]
  tags                = local.tags
}

resource "azurerm_subnet" "bastion" {
  name                            = "AzureBastionSubnet"
  resource_group_name             = data.azurerm_resource_group.platform.name
  virtual_network_name            = azurerm_virtual_network.europe.name
  address_prefixes                = [local.subnets.bastion]
  default_outbound_access_enabled = false
}

resource "azurerm_subnet" "management" {
  name                            = "snet-management"
  resource_group_name             = data.azurerm_resource_group.platform.name
  virtual_network_name            = azurerm_virtual_network.europe.name
  address_prefixes                = [local.subnets.management]
  default_outbound_access_enabled = false
}

resource "azurerm_subnet" "endpoints" {
  name                              = "snet-endpoints"
  resource_group_name               = data.azurerm_resource_group.platform.name
  virtual_network_name              = azurerm_virtual_network.europe.name
  address_prefixes                  = [local.subnets.endpoints]
  default_outbound_access_enabled   = false
  private_endpoint_network_policies = "Enabled"
}

resource "azurerm_subnet" "applications" {
  name                            = "snet-applications"
  resource_group_name             = data.azurerm_resource_group.platform.name
  virtual_network_name            = azurerm_virtual_network.europe.name
  address_prefixes                = [local.subnets.applications]
  default_outbound_access_enabled = false

  service_endpoint {
    service = "Microsoft.Storage"
  }

  delegation {
    name = "app-service"

    service_delegation {
      name    = "Microsoft.Web/serverFarms"
      actions = ["Microsoft.Network/virtualNetworks/subnets/action"]
    }
  }
}

resource "azurerm_network_security_group" "subnet" {
  for_each = local.subnets

  name                = "nsg-orvessa-europe-${each.key}"
  resource_group_name = data.azurerm_resource_group.platform.name
  location            = var.location
  tags                = local.tags
}

resource "azurerm_subnet_network_security_group_association" "subnet" {
  for_each = {
    bastion      = azurerm_subnet.bastion.id
    management   = azurerm_subnet.management.id
    endpoints    = azurerm_subnet.endpoints.id
    applications = azurerm_subnet.applications.id
  }

  subnet_id                 = each.value
  network_security_group_id = azurerm_network_security_group.subnet[each.key].id

  depends_on = [azurerm_network_security_rule.bastion, azurerm_network_security_rule.bastion_staff]
}

resource "azurerm_network_security_rule" "bastion" {
  for_each = local.bastion_rules

  name                        = each.key
  resource_group_name         = data.azurerm_resource_group.platform.name
  network_security_group_name = azurerm_network_security_group.subnet["bastion"].name
  priority                    = each.value.priority
  direction                   = each.value.direction
  access                      = "Allow"
  protocol                    = each.value.protocol
  source_port_range           = "*"
  source_address_prefix       = each.value.source
  destination_address_prefix  = each.value.destination
  destination_port_ranges     = each.value.ports
}

resource "azurerm_network_security_rule" "bastion_staff" {
  name                        = "staff-in"
  resource_group_name         = data.azurerm_resource_group.platform.name
  network_security_group_name = azurerm_network_security_group.subnet["bastion"].name
  priority                    = 100
  direction                   = "Inbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  source_address_prefixes     = var.allowlist
  destination_address_prefix  = "*"
  destination_port_range      = "443"
}

resource "azurerm_network_security_rule" "bastion_to_management" {
  name                        = "bastion-in"
  resource_group_name         = data.azurerm_resource_group.platform.name
  network_security_group_name = azurerm_network_security_group.subnet["management"].name
  priority                    = 100
  direction                   = "Inbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  source_address_prefix       = local.subnets.bastion
  destination_address_prefix  = local.subnets.management
  destination_port_range      = "3389"
}

resource "azurerm_network_security_rule" "remote_desktop" {
  name                        = "remote-desktop-in"
  resource_group_name         = data.azurerm_resource_group.platform.name
  network_security_group_name = azurerm_network_security_group.subnet["management"].name
  priority                    = 200
  direction                   = "Inbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  source_address_prefixes     = local.remote_desktop_sources
  destination_address_prefix  = local.subnets.management
  destination_port_range      = "3389"
}

resource "azurerm_network_security_rule" "applications_to_endpoints" {
  name                        = "applications-in"
  resource_group_name         = data.azurerm_resource_group.platform.name
  network_security_group_name = azurerm_network_security_group.subnet["endpoints"].name
  priority                    = 100
  direction                   = "Inbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  source_address_prefix       = local.subnets.applications
  destination_address_prefix  = local.subnets.endpoints
  destination_port_ranges     = ["443", "1433"]
}

resource "azurerm_network_security_rule" "deny_inbound" {
  for_each = toset(["management", "endpoints", "applications"])

  name                        = "everything-else-in"
  resource_group_name         = data.azurerm_resource_group.platform.name
  network_security_group_name = azurerm_network_security_group.subnet[each.key].name
  priority                    = 4000
  direction                   = "Inbound"
  access                      = "Deny"
  protocol                    = "*"
  source_port_range           = "*"
  source_address_prefix       = "*"
  destination_address_prefix  = "*"
  destination_port_range      = "*"
}
