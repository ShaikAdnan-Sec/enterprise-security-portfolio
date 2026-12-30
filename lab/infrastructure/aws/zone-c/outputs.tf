output "cluster_name" {
  description = "Name of the EKS cluster."
  value       = module.platform.cluster_name
}

output "balancer_address" {
  description = "Public name of the load balancer."
  value       = module.platform.balancer_address
}

output "firewall" {
  description = "The web ACL in front of the load balancer."
  value       = module.platform.firewall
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
  description = "Bucket in the security account that receives the production logs."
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

output "monitoring" {
  description = "Addresses of Elastic Security and the password its log shippers use."
  sensitive   = true
  value = {
    private_address  = local.siem_address
    public_address   = data.aws_instance.siem.public_ip
    elastic_password = data.aws_ssm_parameter.siem["elastic-password"].value
    shipper_password = data.aws_ssm_parameter.siem["shipper-password"].value
    authority        = data.aws_ssm_parameter.siem["authority"].value
  }
}

output "releases" {
  description = "Bucket that holds the Android app production ships."
  value       = module.platform.releases
}
