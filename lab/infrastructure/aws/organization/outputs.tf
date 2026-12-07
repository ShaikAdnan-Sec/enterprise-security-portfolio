output "organization_id" {
  description = "AWS Organization ID."
  value       = aws_organizations_organization.this.id
}

output "root_id" {
  description = "Organization root ID."
  value       = aws_organizations_organization.this.roots[0].id
}

output "organizational_unit_ids" {
  description = "Organizational unit IDs by key."
  value       = local.ou_ids
}

output "account_ids" {
  description = "Member account IDs by account key."
  value       = { for key, account in aws_organizations_account.member : key => account.id }
}

output "access_role_arns" {
  description = "Role the management account assumes to administer each member account."
  value       = { for key, account in aws_organizations_account.member : key => "arn:aws:iam::${account.id}:role/OrganizationAccountAccessRole" }
}
