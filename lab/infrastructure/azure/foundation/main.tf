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
