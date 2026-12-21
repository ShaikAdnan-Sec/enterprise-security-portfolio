output "account_ids" {
  description = "Accounts Zone C is built in, stored as GitHub repository variables."
  value       = { for name in ["zone-c-prod", "security"] : name => local.account_ids[name] }
}
