data "azurerm_subscription" "current" {}

data "azuread_client_config" "current" {}

locals {
  github_issuer   = "https://token.actions.githubusercontent.com"
  github_audience = "api://AzureADTokenExchange"
  github_sub      = "repo:${split("/", var.github_repository)[0]}@${var.github_owner_id}/${split("/", var.github_repository)[1]}@${var.github_repository_id}"

  tags = {
    lab-zone    = "d"
    lab-phase   = "1"
    lab-stack   = "azure-foundation"
    lab-managed = "terraform"
  }

  assignable_roles = {
    key_vault_crypto_user         = "12338af0-0e69-4776-bea7-57ae8d297424"
    key_vault_reader              = "21090545-7ca7-4776-b22c-e363652d74d2"
    storage_blob_data_contributor = "ba92f5b4-2d11-453d-a403-e96b0029c9fe"
    storage_blob_data_reader      = "2a2b9908-6ea1-4ae2-8e65-a410df84e7d1"
  }

  assignable_role_ids = join(", ", values(local.assignable_roles))

  plan_subjects = {
    pull-request = "${local.github_sub}:pull_request"
    main         = "${local.github_sub}:ref:refs/heads/main"
  }
}

resource "azurerm_resource_group" "platform" {
  name     = "rg-orvessa-europe-platform"
  location = var.location
  tags     = local.tags
}

resource "azurerm_resource_group" "running" {
  name     = "rg-orvessa-europe-running"
  location = var.location
  tags     = merge(local.tags, { lab-lifecycle = "on-demand" })
}

resource "azurerm_resource_group" "operations" {
  name     = "rg-lab-operations"
  location = var.location
  tags     = local.tags
}

resource "azurerm_consumption_budget_subscription" "lab" {
  name            = "orvessa-europe-monthly"
  subscription_id = data.azurerm_subscription.current.id
  amount          = var.monthly_budget
  time_grain      = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01'T'00:00:00Z", timestamp())
  }

  dynamic "notification" {
    for_each = [50, 80, 100]

    content {
      enabled        = true
      threshold      = notification.value
      operator       = "GreaterThan"
      threshold_type = "Actual"
      contact_emails = [var.alert_email]
    }
  }

  notification {
    enabled        = true
    threshold      = 100
    operator       = "GreaterThan"
    threshold_type = "Forecasted"
    contact_emails = [var.alert_email]
  }

  lifecycle {
    ignore_changes = [time_period]
  }
}

data "azurerm_policy_definition" "allowed_locations" {
  display_name = "Allowed locations"
}

data "azurerm_policy_definition" "allowed_vm_skus" {
  display_name = "Allowed virtual machine size SKUs"
}

data "azurerm_policy_definition" "require_rg_tag" {
  display_name = "Require a tag on resource groups"
}

resource "azurerm_subscription_policy_assignment" "allowed_locations" {
  name                 = "lab-allowed-locations"
  display_name         = "Lab guardrail: allowed locations"
  description          = "Lab cost and safety limit. Not part of the Orvessa control set under assessment."
  subscription_id      = data.azurerm_subscription.current.id
  policy_definition_id = data.azurerm_policy_definition.allowed_locations.id

  parameters = jsonencode({
    listOfAllowedLocations = { value = var.allowed_locations }
  })
}

resource "azurerm_subscription_policy_assignment" "allowed_vm_skus" {
  name                 = "lab-allowed-vm-skus"
  display_name         = "Lab guardrail: allowed virtual machine sizes"
  description          = "Lab cost limit. Not part of the Orvessa control set under assessment."
  subscription_id      = data.azurerm_subscription.current.id
  policy_definition_id = data.azurerm_policy_definition.allowed_vm_skus.id

  parameters = jsonencode({
    listOfAllowedSKUs = { value = var.allowed_vm_skus }
  })
}

resource "azurerm_subscription_policy_assignment" "require_rg_tag" {
  name                 = "lab-require-zone-tag"
  display_name         = "Lab guardrail: resource groups carry lab-zone"
  description          = "Cost allocation per zone and phase."
  subscription_id      = data.azurerm_subscription.current.id
  policy_definition_id = data.azurerm_policy_definition.require_rg_tag.id

  parameters = jsonencode({
    tagName = { value = "lab-zone" }
  })
}

resource "azuread_application_registration" "plan" {
  display_name     = "lab-github-terraform-plan"
  description      = "Read-only Terraform plans from pull requests and main"
  sign_in_audience = "AzureADMyOrg"
}

resource "azuread_application_registration" "apply" {
  display_name     = "lab-github-terraform-apply"
  description      = "Terraform apply from the protected GitHub environment only"
  sign_in_audience = "AzureADMyOrg"
}

resource "azuread_application_owner" "plan" {
  application_id  = azuread_application_registration.plan.id
  owner_object_id = data.azuread_client_config.current.object_id
}

resource "azuread_application_owner" "apply" {
  application_id  = azuread_application_registration.apply.id
  owner_object_id = data.azuread_client_config.current.object_id
}

resource "azuread_service_principal" "plan" {
  client_id = azuread_application_registration.plan.client_id
  owners    = [data.azuread_client_config.current.object_id]
}

resource "azuread_service_principal" "apply" {
  client_id = azuread_application_registration.apply.client_id
  owners    = [data.azuread_client_config.current.object_id]
}

resource "azuread_application_federated_identity_credential" "plan" {
  for_each = local.plan_subjects

  application_id = azuread_application_registration.plan.id
  display_name   = "github-${each.key}"
  description    = "GitHub Actions ${each.key} plans for ${var.github_repository}"
  audiences      = [local.github_audience]
  issuer         = local.github_issuer
  subject        = each.value
}

resource "azuread_application_federated_identity_credential" "apply" {
  application_id = azuread_application_registration.apply.id
  display_name   = "github-${var.apply_environment}"
  description    = "GitHub Actions ${var.apply_environment} environment for ${var.github_repository}"
  audiences      = [local.github_audience]
  issuer         = local.github_issuer
  subject        = "${local.github_sub}:environment:${var.apply_environment}"
}

resource "azurerm_role_assignment" "plan_reader" {
  scope                = data.azurerm_subscription.current.id
  role_definition_name = "Reader"
  principal_id         = azuread_service_principal.plan.object_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "apply_contributor" {
  scope                = data.azurerm_subscription.current.id
  role_definition_name = "Contributor"
  principal_id         = azuread_service_principal.apply.object_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "apply_limited_access_administrator" {
  scope                = azurerm_resource_group.platform.id
  role_definition_name = "Role Based Access Control Administrator"
  principal_id         = azuread_service_principal.apply.object_id
  principal_type       = "ServicePrincipal"
  description          = "Lets the pipeline give Orvessa Europe's workload identities three data roles on the platform, and no other role to anyone."
  condition_version    = "2.0"

  condition = <<-EOT
    (
     (!(ActionMatches{'Microsoft.Authorization/roleAssignments/write'}))
     OR
     (@Request[Microsoft.Authorization/roleAssignments:RoleDefinitionId] ForAnyOfAnyValues:GuidEquals {${local.assignable_role_ids}}
      AND
      @Request[Microsoft.Authorization/roleAssignments:PrincipalType] StringEqualsIgnoreCase 'ServicePrincipal')
    )
    AND
    (
     (!(ActionMatches{'Microsoft.Authorization/roleAssignments/delete'}))
     OR
     (@Resource[Microsoft.Authorization/roleAssignments:RoleDefinitionId] ForAnyOfAnyValues:GuidEquals {${local.assignable_role_ids}}
      AND
      @Resource[Microsoft.Authorization/roleAssignments:PrincipalType] StringEqualsIgnoreCase 'ServicePrincipal')
    )
  EOT
}

resource "azuread_application_registration" "off" {
  display_name     = "lab-github-switch-off"
  description      = "Removes the running part of Zone D after use and every night"
  sign_in_audience = "AzureADMyOrg"
}

resource "azuread_application_owner" "off" {
  application_id  = azuread_application_registration.off.id
  owner_object_id = data.azuread_client_config.current.object_id
}

resource "azuread_service_principal" "off" {
  client_id = azuread_application_registration.off.client_id
  owners    = [data.azuread_client_config.current.object_id]
}

resource "azuread_application_federated_identity_credential" "off" {
  application_id = azuread_application_registration.off.id
  display_name   = "github-${var.off_environment}"
  description    = "GitHub Actions ${var.off_environment} environment for ${var.github_repository}"
  audiences      = [local.github_audience]
  issuer         = local.github_issuer
  subject        = "${local.github_sub}:environment:${var.off_environment}"
}

resource "azurerm_role_definition" "switch_off" {
  name        = "Lab switch-off"
  scope       = azurerm_resource_group.running.id
  description = "Reads and deletes what runs in Zone D, and can create or change nothing."

  permissions {
    actions = [
      "*/read",
      "*/delete",
    ]

    not_actions = [
      "Microsoft.Authorization/*/delete",
      "Microsoft.Resources/subscriptions/resourceGroups/delete",
    ]
  }

  assignable_scopes = [azurerm_resource_group.running.id]
}

resource "azurerm_role_assignment" "switch_off" {
  scope              = azurerm_resource_group.running.id
  role_definition_id = azurerm_role_definition.switch_off.role_definition_resource_id
  principal_id       = azuread_service_principal.off.object_id
  principal_type     = "ServicePrincipal"
}
