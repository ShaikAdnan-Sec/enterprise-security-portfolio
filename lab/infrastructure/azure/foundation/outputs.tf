output "tenant_id" {
  description = "Entra ID tenant of the lab subscription."
  value       = data.azurerm_subscription.current.tenant_id
}

output "subscription_id" {
  description = "Subscription that hosts Orvessa Europe B.V."
  value       = data.azurerm_subscription.current.subscription_id
}

output "plan_client_id" {
  description = "Client ID GitHub Actions uses for read-only plans."
  value       = azuread_application_registration.plan.client_id
}

output "apply_client_id" {
  description = "Client ID GitHub Actions uses to apply changes from the protected environment."
  value       = azuread_application_registration.apply.client_id
}

output "platform_resource_group" {
  description = "Resource group for the Orvessa Europe platform."
  value       = azurerm_resource_group.platform.name
}

output "running_resource_group" {
  description = "Resource group that holds everything charged by the hour. It is emptied when Zone D is switched off."
  value       = azurerm_resource_group.running.name
}

output "off_client_id" {
  description = "Client ID GitHub Actions uses to switch Zone D off."
  value       = azuread_application_registration.off.client_id
}
