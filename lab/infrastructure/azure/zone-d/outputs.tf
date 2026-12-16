output "settlement_address" {
  description = "Address of the settlement service while Zone D is on."
  value       = "https://${local.application_names["settlement"]}.azurewebsites.net"
}

output "storage_account" {
  description = "Storage account that holds the settlement files."
  value       = azurerm_storage_account.settlement.name
}

output "application_names" {
  description = "App Service applications by purpose."
  value       = local.application_names
}
