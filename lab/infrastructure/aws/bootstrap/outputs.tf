output "state_bucket" {
  description = "S3 bucket that holds Terraform state for every lab stack."
  value       = aws_s3_bucket.state.bucket
}

output "state_kms_key_arn" {
  description = "KMS key that encrypts Terraform state."
  value       = aws_kms_key.state.arn
}

output "plan_role_arn" {
  description = "Role GitHub Actions assumes for read-only plans."
  value       = aws_iam_role.plan.arn
}

output "apply_role_arn" {
  description = "Role GitHub Actions assumes to apply changes from the protected environment."
  value       = aws_iam_role.apply.arn
}

output "backend_config" {
  description = "Backend settings for the other stacks, written to backend.hcl."
  value       = <<-EOT
    bucket       = "${aws_s3_bucket.state.bucket}"
    region       = "${var.region}"
    encrypt      = true
    kms_key_id   = "${aws_kms_key.state.arn}"
    use_lockfile = true
  EOT
}

output "zone_d_role_arn" {
  description = "Role GitHub Actions assumes to keep the Zone D state and read the sealed draw."
  value       = aws_iam_role.zone_d.arn
}

output "zone_c_role_arns" {
  description = "Roles GitHub Actions assumes to build Zone C and to switch it off."
  value       = { for key, role in aws_iam_role.zone_c : key => role.arn }
}

output "images_role_arn" {
  description = "Role GitHub Actions assumes to build the machine images."
  value       = aws_iam_role.images.arn
}

output "zone_a_role_arns" {
  description = "Roles GitHub Actions assumes to build Zone A and to switch it off."
  value       = { for key, role in aws_iam_role.zone_a : key => role.arn }
}

output "zone_b_role_arns" {
  description = "Roles GitHub Actions assumes to build Zone B and to switch it off."
  value       = { for key, role in aws_iam_role.zone_b : key => role.arn }
}
