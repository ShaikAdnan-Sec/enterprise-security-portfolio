output "account_ids" {
  description = "Accounts Zone C is built in, stored as GitHub repository variables."
  value       = { for name in ["zone-c-prod", "zone-c-staging", "security", "sandbox"] : name => local.account_ids[name] }
}

output "assistant_tests_role" {
  description = "Role in staging that the live tests of the support assistant ask the model with."
  value       = aws_iam_role.assistant_tests.name
}
