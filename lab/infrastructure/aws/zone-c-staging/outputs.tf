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
