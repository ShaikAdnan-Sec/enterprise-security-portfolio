output "cluster_name" {
  description = "Name of the EKS cluster."
  value       = module.platform.cluster_name
}

output "balancer_address" {
  description = "Public name of the load balancer."
  value       = module.platform.balancer_address
}

output "database" {
  description = "Address and master user of PostgreSQL, and the secret in which RDS keeps the master password."
  value       = module.platform.database
}

output "documents" {
  description = "Buckets for identity documents and their exports."
  value       = module.platform.documents
}

output "log_bucket" {
  description = "Bucket in the security account that receives staging's logs."
  value       = module.archive.bucket.id
}

output "authority" {
  description = "Certificate of the lab authority that signed the gateway certificate."
  value       = module.platform.authority
}

output "gateway_certificate" {
  description = "Certificate of the gateway."
  value       = module.platform.gateway_certificate
}

output "gateway_key" {
  description = "Private key of the gateway certificate."
  value       = module.platform.gateway_key
  sensitive   = true
}

output "pipeline_key" {
  description = "Stored key the pipeline deploys with, which is SC-60."
  sensitive   = true
  value = {
    AWS_ACCESS_KEY_ID     = aws_iam_access_key.pipeline.id
    AWS_SECRET_ACCESS_KEY = aws_iam_access_key.pipeline.secret
  }
}

output "committed" {
  description = "What was once committed to the company's repository, which is SC-29."
  sensitive   = true
  value = {
    access_key_id     = aws_iam_access_key.developer.id
    secret_access_key = aws_iam_access_key.developer.secret
    database_password = random_password.committed.result
    database_host     = "wallet-db.staging.orvessapay.example"
    documents_bucket  = module.platform.documents.documents
  }
}
