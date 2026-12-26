resource "aws_iam_access_key" "pipeline" {
  user = aws_iam_user.pipeline.name
}

resource "aws_eks_access_entry" "pipeline" {
  cluster_name  = module.platform.cluster_name
  principal_arn = aws_iam_user.pipeline.arn
}

resource "aws_eks_access_policy_association" "pipeline" {
  cluster_name  = module.platform.cluster_name
  principal_arn = aws_eks_access_entry.pipeline.principal_arn
  policy_arn    = "${local.arn}:eks::aws:cluster-access-policy/AmazonEKSEditPolicy"

  access_scope {
    type       = "namespace"
    namespaces = ["orvessapay"]
  }
}

resource "aws_vpc_security_group_ingress_rule" "tunnel" {
  description                  = "The cluster's API from the gateway instance, for the pipeline's tunnel"
  security_group_id            = module.platform.access.cluster_group
  referenced_security_group_id = module.platform.access.gateway_group
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
}
