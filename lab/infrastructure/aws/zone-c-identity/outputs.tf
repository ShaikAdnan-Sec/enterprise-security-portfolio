output "account_ids" {
  description = "Accounts Zone C is built in, stored as GitHub repository variables."
  value       = { for name in ["zone-c-prod", "zone-c-staging", "security", "sandbox"] : name => local.account_ids[name] }
}
