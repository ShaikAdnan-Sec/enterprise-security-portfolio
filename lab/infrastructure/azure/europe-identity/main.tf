data "azurerm_subscription" "current" {}

data "azuread_client_config" "current" {}

data "azuread_domains" "initial" {
  only_initial = true
}

data "azurerm_resource_group" "platform" {
  name = var.platform_resource_group
}

data "azurerm_resource_group" "running" {
  name = var.running_resource_group
}

locals {
  suffix = substr(sha256(var.subscription_id), 0, 8)
  origin = "https://app-orvessa-settlement-${local.suffix}.azurewebsites.net"

  tags = {
    lab-zone    = "d"
    lab-phase   = "1"
    lab-stack   = "azure-europe-identity"
    lab-managed = "terraform"
  }

  workloads = {
    settlement = "Runs the settlement service"
    installer  = "Installs the database and loads the synthetic history"
    bank       = "Plays the bank that executes payment files"
  }

  app_roles = {
    "Settlement.Prepare"    = { name = "Settlement Operations", description = "Imports captures, enters rates and prepares batches", id = "5a2c7d0e-6f43-4a5b-9d0b-2b3c1f6e7a01" }
    "Settlement.Approve"    = { name = "Finance", description = "Approves batches and account changes", id = "5a2c7d0e-6f43-4a5b-9d0b-2b3c1f6e7a02" }
    "Settlement.Compliance" = { name = "Compliance", description = "Holds payouts and reads the audit trail", id = "5a2c7d0e-6f43-4a5b-9d0b-2b3c1f6e7a03" }
    "Settlement.Administer" = { name = "Platform administration", description = "Reads the audit trail", id = "5a2c7d0e-6f43-4a5b-9d0b-2b3c1f6e7a04" }
  }

  contractors = {
    owner  = { email = var.contractor_owner_email, name = "Joris Kuiper (Polder Cloud Consulting)", role = "Owner" }
    reader = { email = var.contractor_reader_email, name = "Nadia Haddad (Polder Cloud Consulting)", role = "Reader" }
  }
}

resource "azurerm_user_assigned_identity" "workload" {
  for_each = local.workloads

  name                = "id-orvessa-${each.key}"
  resource_group_name = data.azurerm_resource_group.platform.name
  location            = data.azurerm_resource_group.platform.location
  tags                = merge(local.tags, { purpose = each.value })
}

resource "azuread_application_registration" "settlement" {
  display_name                   = "Orvessa Europe Settlement"
  description                    = "Staff sign-in to the settlement service"
  sign_in_audience               = "AzureADMyOrg"
  homepage_url                   = local.origin
  requested_access_token_version = 2
}

resource "azuread_application_owner" "settlement" {
  application_id  = azuread_application_registration.settlement.id
  owner_object_id = data.azuread_client_config.current.object_id
}

resource "azuread_application_redirect_uris" "settlement" {
  application_id = azuread_application_registration.settlement.id
  type           = "Web"
  redirect_uris  = ["${local.origin}/signin-oidc", "${local.origin}/signout-callback-oidc"]
}

resource "azuread_application_app_role" "settlement" {
  for_each = local.app_roles

  application_id       = azuread_application_registration.settlement.id
  role_id              = each.value.id
  allowed_member_types = ["User"]
  display_name         = each.value.name
  description          = each.value.description
  value                = each.key
}

resource "azuread_application_federated_identity_credential" "settlement" {
  application_id = azuread_application_registration.settlement.id
  display_name   = "settlement-managed-identity"
  description    = "The settlement service proves itself with its managed identity, so the application has no secret"
  audiences      = ["api://AzureADTokenExchange"]
  issuer         = "https://login.microsoftonline.com/${data.azurerm_subscription.current.tenant_id}/v2.0"
  subject        = azurerm_user_assigned_identity.workload["settlement"].principal_id
}

resource "azuread_service_principal" "settlement" {
  client_id                    = azuread_application_registration.settlement.client_id
  app_role_assignment_required = true
  owners                       = [data.azuread_client_config.current.object_id]

  depends_on = [azuread_application_app_role.settlement]
}

data "azuread_service_principal" "microsoft_graph" {
  client_id = "00000003-0000-0000-c000-000000000000"
}

resource "azuread_service_principal_delegated_permission_grant" "sign_in" {
  service_principal_object_id          = azuread_service_principal.settlement.object_id
  resource_service_principal_object_id = data.azuread_service_principal.microsoft_graph.object_id
  claim_values                         = ["openid", "profile"]
}

resource "random_password" "staff" {
  for_each = var.staff

  length           = 24
  min_lower        = 2
  min_upper        = 2
  min_numeric      = 2
  min_special      = 2
  override_special = "!#%*-_=+"
}

resource "azuread_user" "staff" {
  for_each = var.staff

  user_principal_name   = "${each.key}@${data.azuread_domains.initial.domains[0].domain_name}"
  display_name          = each.value.name
  company_name          = "Orvessa Europe B.V."
  password              = random_password.staff[each.key].result
  force_password_change = true
}

resource "azuread_app_role_assignment" "staff" {
  for_each = var.staff

  app_role_id         = local.app_roles[each.value.role].id
  principal_object_id = azuread_user.staff[each.key].object_id
  resource_object_id  = azuread_service_principal.settlement.object_id
}

resource "azuread_invitation" "contractor" {
  for_each = local.contractors

  user_email_address = each.value.email
  user_display_name  = each.value.name
  redirect_url       = "https://portal.azure.com"
}

resource "terraform_data" "contractor_sign_in" {
  for_each = local.contractors

  triggers_replace = [azuread_invitation.contractor[each.key].user_id, var.contractors_may_sign_in]

  provisioner "local-exec" {
    command = "az ad user update --id ${azuread_invitation.contractor[each.key].user_id} --account-enabled ${var.contractors_may_sign_in}"
  }
}

resource "azurerm_role_assignment" "contractor" {
  for_each = local.contractors

  scope                = data.azurerm_subscription.current.id
  role_definition_name = each.value.role
  principal_id         = azuread_invitation.contractor[each.key].user_id
  principal_type       = "User"
  description          = "Polder Cloud Consulting, Azure migration support"

  depends_on = [terraform_data.contractor_sign_in]
}

resource "azurerm_role_assignment" "server_sign_in" {
  for_each = { for pair in setproduct(var.server_administrators, ["Virtual Machine Administrator Login", "Reader"]) : "${pair[0]}/${pair[1]}" => pair }

  scope                = data.azurerm_resource_group.running.id
  role_definition_name = each.value[1]
  principal_id         = azuread_user.staff[each.value[0]].object_id
  principal_type       = "User"
  description          = "Signs in to the management server through Bastion while Zone D is on"
}
