output "settlement_client_id" {
  description = "Client ID of the settlement application, set as a variable for the Zone D workflow."
  value       = azuread_application_registration.settlement.client_id
}

output "settlement_origin" {
  description = "Address of the settlement service while Zone D is on."
  value       = local.origin
}

output "staff_passwords" {
  description = "First passwords of the staff accounts. Each must be changed at first sign-in, when a second factor is registered as well."
  value       = { for upn, user in azuread_user.staff : user.user_principal_name => random_password.staff[upn].result }
  sensitive   = true
}

output "contractor_ids" {
  description = "Object IDs of the two guest accounts, used to confirm whether they may sign in."
  value       = { for key, invitation in azuread_invitation.contractor : key => invitation.user_id }
}
