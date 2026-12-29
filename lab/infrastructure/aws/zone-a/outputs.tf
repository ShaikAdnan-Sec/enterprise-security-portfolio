output "controllers" {
  description = "Instance IDs of the domain controllers, by name."
  value       = { for name, instance in aws_instance.controller : name => instance.id }
}

output "forest_secret" {
  description = "Secrets Manager secret with the forest administrator's password for this session."
  value       = aws_secretsmanager_secret.forest.name
}

output "transfer_bucket" {
  description = "Bucket that carries the build's files to the domain controllers over Session Manager."
  value       = aws_s3_bucket.transfer.bucket
}
