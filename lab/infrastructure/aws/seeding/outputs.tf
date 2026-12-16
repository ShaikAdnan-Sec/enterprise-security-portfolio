output "secret_name" {
  description = "Secret that holds the seed of every draw, one labelled version per draw."
  value       = aws_secretsmanager_secret.seed.name
}

output "reader_role_arn" {
  description = "Only role the secret's policy allows to read a seed."
  value       = aws_iam_role.reader.arn
}
