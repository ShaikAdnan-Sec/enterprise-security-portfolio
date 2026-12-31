output "sdc01" {
  description = "Instance ID of SDC01."
  value       = aws_instance.sdc01.id
}

output "secrets" {
  description = "Secrets Manager secrets made for this session, by purpose."
  value       = { for key, secret in aws_secretsmanager_secret.session : key => secret.name }
}

output "transfer_bucket" {
  description = "Bucket that carries the build's files to Sendera's servers over Session Manager."
  value       = aws_s3_bucket.transfer.bucket
}

output "image" {
  description = "Name of the image Sendera's servers start from."
  value       = data.aws_ami.sendera.name
}
