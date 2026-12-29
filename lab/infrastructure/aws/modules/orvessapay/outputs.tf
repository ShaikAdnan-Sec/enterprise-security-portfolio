output "network" {
  description = "What another network needs to be connected to the worker nodes."
  value = {
    id           = aws_vpc.this.id
    range        = aws_vpc.this.cidr_block
    zones        = local.zones
    node_routes  = aws_route_table.this["nodes"].id
    node_subnets = { for key, subnet in local.subnets : key => subnet.cidr if subnet.table == "nodes" }
  }
}

output "cluster_name" {
  description = "Name of the EKS cluster."
  value       = aws_eks_cluster.this.name
}

output "cluster_log" {
  description = "Log group of the EKS cluster."
  value       = local.cluster_log
}

output "balancer_address" {
  description = "Public name of the load balancer."
  value       = aws_lb.this.dns_name
}

output "database" {
  description = "Address and master user of PostgreSQL, the range of its subnets, and the secret in which RDS keeps the master password."
  value = {
    range      = cidrsubnet(var.network, 7, 4)
    host       = aws_db_instance.this.address
    master     = aws_db_instance.this.username
    secret_arn = aws_db_instance.this.master_user_secret[0].secret_arn
  }
}

output "documents" {
  description = "Buckets for identity documents and their exports."
  value       = local.documents
}

output "authority" {
  description = "Certificate of the environment's own authority."
  value       = tls_self_signed_cert.authority.cert_pem
}

output "authority_key" {
  description = "Private key of the environment's own authority."
  value       = tls_private_key.certificate["authority"].private_key_pem
  sensitive   = true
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

output "sizes" {
  description = "What the environment is charged for by the hour, which tests hold to the approved price."
  value = {
    nodes    = "${aws_eks_node_group.this.scaling_config[0].desired_size} x ${one(aws_eks_node_group.this.instance_types)}"
    database = aws_db_instance.this.instance_class
    gateway  = aws_instance.egress.instance_type
  }
}

output "access" {
  description = "What a tunnel through the gateway instance to the cluster's API needs."
  value = {
    cluster_group = aws_eks_cluster.this.vpc_config[0].cluster_security_group_id
    gateway_group = aws_security_group.egress.id
    gateway_name  = aws_instance.egress.tags["Name"]
  }
}

output "document_store" {
  description = "Bucket for identity documents, on its own because what needs it is built before anything charged by the hour."
  value       = aws_s3_bucket.kyc["documents"].arn
}

output "firewall" {
  description = "The web ACL in front of the load balancer, or null without one."
  value       = var.firewall ? { name = one(aws_wafv2_web_acl.this[*].name), arn = one(aws_wafv2_web_acl.this[*].arn) } : null
}

output "firewall_log" {
  description = "Name of the log group the firewall writes to, known before anything is built, or null without a firewall."
  value       = var.firewall ? local.firewall_log : null
}


output "releases" {
  description = "Bucket that holds the Android app this environment ships."
  value       = aws_s3_bucket.releases.id
}
