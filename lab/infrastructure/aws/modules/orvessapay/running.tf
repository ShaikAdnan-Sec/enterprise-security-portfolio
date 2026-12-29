data "aws_ami" "ubuntu" {
  owners      = ["099720109477"]
  most_recent = true

  filter {
    name   = "name"
    values = [for day in range(7, 64) : "ubuntu/images/hvm-ssd-gp3/ubuntu-*-26.04-arm64-server-${formatdate("YYYYMMDD", timeadd(plantimestamp(), "-${24 * day}h"))}*"]
  }
}

resource "aws_instance" "egress" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = "t4g.nano"
  subnet_id                   = local.subnet_ids["public"][0]
  vpc_security_group_ids      = [aws_security_group.egress.id]
  iam_instance_profile        = aws_iam_instance_profile.egress.name
  associate_public_ip_address = true
  ebs_optimized               = true
  source_dest_check           = false
  user_data_replace_on_change = true
  user_data                   = templatefile("${path.module}/egress.yaml.tftpl", { network = aws_vpc.this.cidr_block })

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 8
    encrypted   = true
    tags        = merge(var.tags, local.hourly)
  }

  tags = merge(local.hourly, { Name = "${var.name}-egress" })

  lifecycle {
    ignore_changes = [ami]
  }
}

resource "aws_route" "egress" {
  route_table_id         = aws_route_table.this["nodes"].id
  destination_cidr_block = "0.0.0.0/0"
  network_interface_id   = aws_instance.egress.primary_network_interface_id
}

resource "aws_cloudwatch_log_group" "this" {
  for_each = {
    cluster  = local.cluster_log
    database = "/aws/rds/instance/${var.name}/postgresql"
  }

  name              = each.value
  retention_in_days = 365
}

resource "aws_eks_cluster" "this" {
  name                          = var.name
  role_arn                      = aws_iam_role.platform["cluster"].arn
  version                       = var.kubernetes_version
  enabled_cluster_log_types     = ["api", "audit", "authenticator", "controllerManager", "scheduler"]
  bootstrap_self_managed_addons = false
  deletion_protection           = false

  access_config {
    authentication_mode                         = "API"
    bootstrap_cluster_creator_admin_permissions = true
  }

  upgrade_policy {
    support_type = "STANDARD"
  }

  kubernetes_network_config {
    service_ipv4_cidr = "10.96.0.0/16"
  }

  vpc_config {
    subnet_ids              = local.subnet_ids["nodes"]
    endpoint_private_access = true
    endpoint_public_access  = true
    public_access_cidrs     = var.reachable
  }

  tags = local.hourly

  depends_on = [aws_cloudwatch_log_group.this, aws_iam_role_policy_attachment.platform]
}

resource "aws_eks_access_entry" "owner" {
  cluster_name  = aws_eks_cluster.this.name
  principal_arn = "${local.arn}:iam::${var.account_id}:role/OrganizationAccountAccessRole"
}

resource "aws_eks_access_policy_association" "owner" {
  cluster_name  = aws_eks_cluster.this.name
  principal_arn = aws_eks_access_entry.owner.principal_arn
  policy_arn    = "${local.arn}:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy"

  access_scope {
    type = "cluster"
  }
}

data "aws_eks_addon_version" "this" {
  for_each = toset(["vpc-cni", "kube-proxy", "coredns", "eks-pod-identity-agent"])

  addon_name         = each.value
  kubernetes_version = var.kubernetes_version
}

resource "aws_eks_addon" "before_nodes" {
  for_each = toset(["vpc-cni", "kube-proxy", "eks-pod-identity-agent"])

  cluster_name         = aws_eks_cluster.this.name
  addon_name           = each.value
  addon_version        = data.aws_eks_addon_version.this[each.value].version
  configuration_values = each.value == "vpc-cni" ? jsonencode({ enableNetworkPolicy = "true" }) : null
}

resource "aws_launch_template" "nodes" {
  name                   = "${var.name}-nodes"
  update_default_version = true
  vpc_security_group_ids = [aws_eks_cluster.this.vpc_config[0].cluster_security_group_id, aws_security_group.nodes.id]

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  block_device_mappings {
    device_name = "/dev/xvda"

    ebs {
      volume_type           = "gp3"
      volume_size           = 30
      encrypted             = true
      delete_on_termination = true
    }
  }

  dynamic "tag_specifications" {
    for_each = ["instance", "volume"]

    content {
      resource_type = tag_specifications.value
      tags          = merge(var.tags, local.hourly, { Name = "${var.name}-node" })
    }
  }
}

resource "aws_eks_node_group" "this" {
  cluster_name    = aws_eks_cluster.this.name
  node_group_name = var.name
  node_role_arn   = aws_iam_role.platform["nodes"].arn
  subnet_ids      = local.subnet_ids["nodes"]
  ami_type        = "AL2023_x86_64_STANDARD"
  instance_types  = [var.nodes.type]

  launch_template {
    id      = aws_launch_template.nodes.id
    version = aws_launch_template.nodes.latest_version
  }

  scaling_config {
    desired_size = var.nodes.count
    max_size     = var.nodes.count
    min_size     = var.nodes.count
  }

  update_config {
    max_unavailable = 1
  }

  tags = local.hourly

  depends_on = [aws_eks_addon.before_nodes, aws_iam_role_policy_attachment.platform, aws_route.egress]
}

resource "aws_eks_addon" "coredns" {
  cluster_name  = aws_eks_cluster.this.name
  addon_name    = "coredns"
  addon_version = data.aws_eks_addon_version.this["coredns"].version

  depends_on = [aws_eks_node_group.this]
}

resource "aws_eks_pod_identity_association" "pod" {
  for_each = local.pods

  cluster_name    = aws_eks_cluster.this.name
  namespace       = "orvessapay"
  service_account = each.key
  role_arn        = aws_iam_role.pod[each.key].arn
}

resource "aws_db_subnet_group" "this" {
  name       = var.name
  subnet_ids = local.subnet_ids["data"]
}

resource "aws_db_parameter_group" "this" {
  name   = "${var.name}-postgres18"
  family = "postgres18"

  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }

  parameter {
    name         = "max_connections"
    value        = "150"
    apply_method = "pending-reboot"
  }
}

resource "aws_db_instance" "this" {
  identifier                      = var.name
  engine                          = "postgres"
  engine_version                  = "18"
  instance_class                  = var.database_class
  storage_type                    = "gp3"
  allocated_storage               = 20
  storage_encrypted               = true
  username                        = "orvessapay_master"
  manage_master_user_password     = true
  db_subnet_group_name            = aws_db_subnet_group.this.name
  parameter_group_name            = aws_db_parameter_group.this.name
  vpc_security_group_ids          = [aws_security_group.database.id]
  publicly_accessible             = false
  auto_minor_version_upgrade      = true
  multi_az                        = false
  ca_cert_identifier              = "rds-ca-rsa2048-g1"
  enabled_cloudwatch_logs_exports = ["postgresql"]
  copy_tags_to_snapshot           = true
  backup_retention_period         = 0
  skip_final_snapshot             = true
  deletion_protection             = false
  apply_immediately               = true

  tags = local.hourly

  depends_on = [aws_cloudwatch_log_group.this]
}

resource "aws_lb" "this" {
  name                       = var.name
  load_balancer_type         = "application"
  security_groups            = [aws_security_group.balancer.id]
  subnets                    = local.subnet_ids["public"]
  drop_invalid_header_fields = true
  enable_deletion_protection = false

  access_logs {
    bucket  = var.log_bucket.id
    prefix  = "balancer"
    enabled = true
  }

  tags = local.hourly
}

resource "aws_lb_target_group" "gateway" {
  name                 = var.name
  vpc_id               = aws_vpc.this.id
  target_type          = "instance"
  protocol             = "HTTPS"
  port                 = local.node_ports.public
  deregistration_delay = 15

  health_check {
    protocol = "HTTP"
    port     = local.node_ports.health
    path     = "/healthz"
    interval = 10
  }
}

resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.this.arn
  protocol          = "HTTPS"
  port              = 443
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = aws_acm_certificate.gateway.arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.gateway.arn
  }
}

resource "aws_autoscaling_attachment" "gateway" {
  autoscaling_group_name = aws_eks_node_group.this.resources[0].autoscaling_groups[0].name
  lb_target_group_arn    = aws_lb_target_group.gateway.arn
}

resource "aws_cloudwatch_log_group" "firewall" {
  count = var.firewall ? 1 : 0

  name              = local.firewall_log
  retention_in_days = 365
}

resource "aws_wafv2_web_acl" "this" {
  count = var.firewall ? 1 : 0

  name  = var.name
  scope = "REGIONAL"

  default_action {
    allow {}
  }

  rule {
    name     = "common"
    priority = 10

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesCommonRuleSet"

        rule_action_override {
          name = "SizeRestrictions_BODY"

          action_to_use {
            count {}
          }
        }
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.name}-common"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "large-bodies-outside-document-uploads"
    priority = 15

    action {
      block {}
    }

    statement {
      and_statement {
        statement {
          label_match_statement {
            scope = "LABEL"
            key   = "awswaf:managed:aws:core-rule-set:SizeRestrictions_Body"
          }
        }

        statement {
          not_statement {
            statement {
              byte_match_statement {
                search_string         = "/v1/kyc/documents"
                positional_constraint = "EXACTLY"

                field_to_match {
                  uri_path {}
                }

                text_transformation {
                  priority = 0
                  type     = "NONE"
                }
              }
            }
          }
        }
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.name}-large-bodies"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "known-bad-inputs"
    priority = 20

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesKnownBadInputsRuleSet"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.name}-known-bad-inputs"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "sql-injection"
    priority = 30

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesSQLiRuleSet"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.name}-sql-injection"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = var.name
    sampled_requests_enabled   = true
  }

  tags = local.hourly
}

resource "aws_wafv2_web_acl_association" "this" {
  count = var.firewall ? 1 : 0

  resource_arn = aws_lb.this.arn
  web_acl_arn  = aws_wafv2_web_acl.this[0].arn
}

resource "aws_wafv2_web_acl_logging_configuration" "this" {
  count = var.firewall ? 1 : 0

  resource_arn            = aws_wafv2_web_acl.this[0].arn
  log_destination_configs = [aws_cloudwatch_log_group.firewall[0].arn]
}

