output "build_role_arn" {
  description = "Role in the shared-services account that the images workflow builds with, stored as the repository variable IMAGE_ACCOUNT_ROLE_ARN."
  value       = aws_iam_role.build.arn
}

output "instance_profile" {
  description = "Instance profile every build instance runs with."
  value       = aws_iam_instance_profile.build.name
}
