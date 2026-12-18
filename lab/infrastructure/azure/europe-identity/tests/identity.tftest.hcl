mock_provider "azurerm" {
  mock_data "azurerm_subscription" {
    defaults = {
      id        = "/subscriptions/11111111-1111-1111-1111-111111111111"
      tenant_id = "22222222-2222-2222-2222-222222222222"
    }
  }

  mock_data "azurerm_resource_group" {
    defaults = { location = "swedencentral", id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-orvessa-europe-running" }
  }
}

mock_provider "azuread" {
  mock_data "azuread_client_config" {
    defaults = { object_id = "33333333-3333-3333-3333-333333333333" }
  }

  mock_data "azuread_service_principal" {
    defaults = { object_id = "44444444-4444-4444-4444-444444444444" }
  }

  mock_data "azuread_domains" {
    defaults = { domains = [{ domain_name = "example.onmicrosoft.com" }] }
  }
}

variables {
  subscription_id         = "11111111-1111-1111-1111-111111111111"
  contractor_owner_email  = "joris@contractor.example"
  contractor_reader_email = "nadia@contractor.example"
}

run "sc73_a_contractor_guest_holds_owner_on_the_subscription" {
  command = plan

  assert {
    condition     = azurerm_role_assignment.contractor["owner"].role_definition_name == "Owner" && azurerm_role_assignment.contractor["owner"].scope == "/subscriptions/11111111-1111-1111-1111-111111111111"
    error_message = "SC-73 needs a contractor with Owner on the whole subscription."
  }

  assert {
    condition     = nonsensitive(azuread_invitation.contractor["owner"].user_email_address) == "joris@contractor.example"
    error_message = "SC-73 needs the owner to be an invited guest."
  }

  assert {
    condition     = azurerm_role_assignment.contractor["reader"].role_definition_name == "Reader"
    error_message = "The second contractor only reads."
  }
}

run "sc73_the_guests_cannot_sign_in_between_exercises" {
  command = plan

  assert {
    condition     = !var.contractors_may_sign_in && length(terraform_data.contractor_sign_in) == 2
    error_message = "Guest sign-in must be blocked unless an exercise opens it."
  }
}

run "staff_are_not_asked_for_an_administrators_consent" {
  command = plan

  assert {
    condition     = azuread_service_principal_delegated_permission_grant.sign_in.claim_values == toset(["openid", "profile"])
    error_message = "An application that requires assignment needs its sign-in permissions granted in advance, and no others."
  }
}

run "staff_hold_one_role_each_and_the_application_has_no_secret" {
  command = plan

  assert {
    condition     = toset([for person in values(var.staff) : person.role]) == toset(keys(local.app_roles))
    error_message = "One member of staff per role."
  }

  assert {
    condition     = azuread_service_principal.settlement.app_role_assignment_required && azuread_application_federated_identity_credential.settlement.audiences == tolist(["api://AzureADTokenExchange"])
    error_message = "Only assigned staff sign in, and the application proves itself with its managed identity."
  }
}

run "one_address_cannot_be_both_contractors" {
  command = plan

  variables {
    contractor_reader_email = "Joris@contractor.example"
  }

  expect_failures = [var.contractor_reader_email]
}

run "an_address_entra_id_refuses_is_refused_here_first" {
  command = plan

  variables {
    contractor_owner_email = "lab+joris@contractor.example"
  }

  expect_failures = [var.contractor_owner_email]
}

run "only_the_server_administrator_signs_in_to_the_management_server" {
  command = plan

  assert {
    condition     = toset([for assignment in azurerm_role_assignment.server_sign_in : assignment.role_definition_name]) == toset(["Virtual Machine Administrator Login", "Reader"]) && length(azurerm_role_assignment.server_sign_in) == 2
    error_message = "One member of staff signs in to the management server, with the login role and the Reader role Bastion needs."
  }

  assert {
    condition     = alltrue([for assignment in azurerm_role_assignment.server_sign_in : assignment.principal_type == "User"])
    error_message = "The roles go to a member of staff, never to a guest or a workload."
  }
}

run "a_server_administrator_must_be_one_of_the_staff" {
  command = plan

  variables {
    server_administrators = ["joris.kuiper"]
  }

  expect_failures = [var.server_administrators]
}
