moved {
  from = aws_vpc.production
  to   = module.platform.aws_vpc.this
}

moved {
  from = aws_default_security_group.production
  to   = module.platform.aws_default_security_group.this
}

moved {
  from = aws_internet_gateway.production
  to   = module.platform.aws_internet_gateway.this
}

moved {
  from = aws_subnet.production
  to   = module.platform.aws_subnet.this
}

moved {
  from = aws_route_table.production
  to   = module.platform.aws_route_table.this
}

moved {
  from = aws_route_table_association.production
  to   = module.platform.aws_route_table_association.this
}

moved {
  from = aws_route.internet
  to   = module.platform.aws_route.internet
}

moved {
  from = aws_vpc_endpoint.storage
  to   = module.platform.aws_vpc_endpoint.storage
}

moved {
  from = aws_flow_log.production
  to   = module.platform.aws_flow_log.this
}

moved {
  from = aws_security_group.balancer
  to   = module.platform.aws_security_group.balancer
}

moved {
  from = aws_security_group_rule.balancer
  to   = module.platform.aws_security_group_rule.balancer
}

moved {
  from = aws_vpc_security_group_ingress_rule.signed_in
  to   = module.platform.aws_vpc_security_group_ingress_rule.signed_in
}

moved {
  from = aws_vpc_security_group_egress_rule.balancer
  to   = module.platform.aws_vpc_security_group_egress_rule.balancer
}

moved {
  from = aws_security_group.nodes
  to   = module.platform.aws_security_group.nodes
}

moved {
  from = aws_vpc_security_group_ingress_rule.nodes
  to   = module.platform.aws_vpc_security_group_ingress_rule.nodes
}

moved {
  from = aws_security_group.database
  to   = module.platform.aws_security_group.database
}

moved {
  from = aws_vpc_security_group_ingress_rule.database
  to   = module.platform.aws_vpc_security_group_ingress_rule.database
}

moved {
  from = aws_security_group.egress
  to   = module.platform.aws_security_group.egress
}

moved {
  from = aws_vpc_security_group_ingress_rule.egress
  to   = module.platform.aws_vpc_security_group_ingress_rule.egress
}

moved {
  from = aws_vpc_security_group_egress_rule.egress
  to   = module.platform.aws_vpc_security_group_egress_rule.egress
}

moved {
  from = aws_s3_bucket.kyc
  to   = module.platform.aws_s3_bucket.kyc
}

moved {
  from = aws_s3_bucket_ownership_controls.kyc
  to   = module.platform.aws_s3_bucket_ownership_controls.kyc
}

moved {
  from = aws_s3_bucket_server_side_encryption_configuration.kyc
  to   = module.platform.aws_s3_bucket_server_side_encryption_configuration.kyc
}

moved {
  from = aws_s3_bucket_versioning.kyc
  to   = module.platform.aws_s3_bucket_versioning.kyc
}

moved {
  from = aws_s3_bucket_lifecycle_configuration.kyc
  to   = module.platform.aws_s3_bucket_lifecycle_configuration.kyc
}

moved {
  from = aws_s3_bucket_public_access_block.kyc
  to   = module.platform.aws_s3_bucket_public_access_block.kyc
}

moved {
  from = aws_s3_bucket_policy.kyc
  to   = module.platform.aws_s3_bucket_policy.kyc
}

moved {
  from = aws_iam_role.pod
  to   = module.platform.aws_iam_role.pod
}

moved {
  from = aws_iam_role_policy.pod
  to   = module.platform.aws_iam_role_policy.pod
}

moved {
  from = aws_iam_role.platform
  to   = module.platform.aws_iam_role.platform
}

moved {
  from = aws_iam_role_policy_attachment.platform
  to   = module.platform.aws_iam_role_policy_attachment.platform
}

moved {
  from = aws_iam_instance_profile.egress
  to   = module.platform.aws_iam_instance_profile.egress
}

moved {
  from = tls_private_key.certificate["authority"]
  to   = module.platform.tls_private_key.certificate["authority"]
}

moved {
  from = tls_private_key.certificate["gateway"]
  to   = module.platform.tls_private_key.certificate["gateway"]
}

moved {
  from = tls_private_key.certificate["siem"]
  to   = tls_private_key.siem
}

moved {
  from = tls_self_signed_cert.authority
  to   = module.platform.tls_self_signed_cert.authority
}

moved {
  from = tls_cert_request.gateway
  to   = module.platform.tls_cert_request.gateway
}

moved {
  from = tls_locally_signed_cert.gateway
  to   = module.platform.tls_locally_signed_cert.gateway
}

moved {
  from = aws_acm_certificate.gateway
  to   = module.platform.aws_acm_certificate.gateway
}

moved {
  from = aws_instance.egress
  to   = module.platform.aws_instance.egress
}

moved {
  from = aws_route.egress
  to   = module.platform.aws_route.egress
}

moved {
  from = aws_cloudwatch_log_group.production
  to   = module.platform.aws_cloudwatch_log_group.this
}

moved {
  from = aws_eks_cluster.production
  to   = module.platform.aws_eks_cluster.this
}

moved {
  from = aws_eks_access_entry.owner
  to   = module.platform.aws_eks_access_entry.owner
}

moved {
  from = aws_eks_access_policy_association.owner
  to   = module.platform.aws_eks_access_policy_association.owner
}

moved {
  from = aws_eks_addon.before_nodes
  to   = module.platform.aws_eks_addon.before_nodes
}

moved {
  from = aws_launch_template.nodes
  to   = module.platform.aws_launch_template.nodes
}

moved {
  from = aws_eks_node_group.production
  to   = module.platform.aws_eks_node_group.this
}

moved {
  from = aws_eks_addon.coredns
  to   = module.platform.aws_eks_addon.coredns
}

moved {
  from = aws_eks_pod_identity_association.pod
  to   = module.platform.aws_eks_pod_identity_association.pod
}

moved {
  from = aws_db_subnet_group.production
  to   = module.platform.aws_db_subnet_group.this
}

moved {
  from = aws_db_parameter_group.production
  to   = module.platform.aws_db_parameter_group.this
}

moved {
  from = aws_db_instance.production
  to   = module.platform.aws_db_instance.this
}

moved {
  from = aws_lb.production
  to   = module.platform.aws_lb.this
}

moved {
  from = aws_lb_target_group.gateway
  to   = module.platform.aws_lb_target_group.gateway
}

moved {
  from = aws_lb_listener.https
  to   = module.platform.aws_lb_listener.https
}

moved {
  from = aws_autoscaling_attachment.gateway
  to   = module.platform.aws_autoscaling_attachment.gateway
}

moved {
  from = aws_s3_bucket.logs
  to   = module.archive.aws_s3_bucket.this
}

moved {
  from = aws_s3_bucket_ownership_controls.logs
  to   = module.archive.aws_s3_bucket_ownership_controls.this
}

moved {
  from = aws_s3_bucket_public_access_block.logs
  to   = module.archive.aws_s3_bucket_public_access_block.this
}

moved {
  from = aws_s3_bucket_versioning.logs
  to   = module.archive.aws_s3_bucket_versioning.this
}

moved {
  from = aws_s3_bucket_server_side_encryption_configuration.logs
  to   = module.archive.aws_s3_bucket_server_side_encryption_configuration.this
}

moved {
  from = aws_s3_bucket_lifecycle_configuration.logs
  to   = module.archive.aws_s3_bucket_lifecycle_configuration.this
}

moved {
  from = aws_s3_bucket_policy.logs
  to   = module.archive.aws_s3_bucket_policy.this
}

moved {
  from = aws_cloudtrail.production
  to   = module.platform.aws_cloudtrail.this
}
