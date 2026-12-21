output "cluster_name" {
  description = "Name of the EKS cluster."
  value       = aws_eks_cluster.production.name
}

output "balancer_address" {
  description = "Public name of the load balancer."
  value       = aws_lb.production.dns_name
}

output "database" {
  description = "Address and master user of PostgreSQL, and the secret in which RDS keeps the master password."
  value = {
    host       = aws_db_instance.production.address
    master     = aws_db_instance.production.username
    secret_arn = aws_db_instance.production.master_user_secret[0].secret_arn
  }
}

output "documents" {
  description = "Buckets for identity documents and their exports."
  value       = local.documents
}

output "log_bucket" {
  description = "Bucket in the security account that receives the production logs."
  value       = aws_s3_bucket.logs.id
}

output "authority" {
  description = "Certificate of the lab authority that signed the gateway certificate."
  value       = tls_self_signed_cert.authority.cert_pem
}

output "gateway_certificate" {
  description = "Certificate of the gateway."
  value       = tls_locally_signed_cert.gateway.cert_pem
}

output "gateway_key" {
  description = "Private key of the gateway certificate."
  value       = tls_private_key.certificate["gateway"].private_key_pem
  sensitive   = true
}

output "monitoring" {
  description = "Addresses of Elastic Security and the password its log shippers use."
  sensitive   = true
  value = {
    private_address  = local.siem_address
    public_address   = aws_instance.siem.public_ip
    elastic_password = random_password.siem["elastic"].result
    shipper_password = random_password.siem["shipper"].result
  }
}
