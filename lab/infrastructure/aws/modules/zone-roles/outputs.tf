output "role_arns" {
  description = "The build and the off role of this account."
  value       = { for key, role in aws_iam_role.this : key => role.arn }
}
