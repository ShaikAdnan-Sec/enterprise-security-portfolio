locals {
  siem_address = "10.60.0.10"

  siem_files = {
    "compose.yaml"   = file("${path.module}/../../../monitoring/compose.yaml")
    "setup.sh"       = file("${path.module}/../../../monitoring/setup.sh")
    "collector.yaml" = file("${path.module}/../../../monitoring/collector.yaml")
  }

  siem_secrets = {
    elastic-password = random_password.siem["elastic"].result
    kibana-password  = random_password.siem["kibana"].result
    kibana-key       = random_password.siem["key"].result
    shipper-password = random_password.siem["shipper"].result
    certificate      = tls_locally_signed_cert.siem.cert_pem
    certificate-key  = tls_private_key.siem.private_key_pem
    authority        = module.platform.authority
  }

  siem_start = templatefile("${path.module}/siem.yaml.tftpl", {
    files              = local.siem_files
    region             = var.region
    queues             = { for name, queue in aws_sqs_queue.logs : name => queue.url }
    log_group          = "${local.arn}:logs:${var.region}:${var.production_account_id}:log-group:${module.platform.cluster_log}:*"
    firewall_log_group = "${local.arn}:logs:${var.region}:${var.production_account_id}:log-group:${module.platform.firewall_log}:*"
    reader_role        = aws_iam_role.log_reader.arn
  })

  log_sources = {
    trail    = "AWSLogs/${var.production_account_id}/CloudTrail/"
    flow     = "vpc/"
    balancer = "balancer/"
  }
}

resource "random_password" "siem" {
  for_each = toset(["elastic", "kibana", "shipper", "key"])

  length  = 32
  special = false
}

resource "tls_private_key" "siem" {
  algorithm   = "ECDSA"
  ecdsa_curve = "P256"
}

resource "tls_cert_request" "siem" {
  private_key_pem = tls_private_key.siem.private_key_pem
  dns_names       = ["siem.orvessa.example", "kibana.orvessa.example"]

  subject {
    common_name = "siem.orvessa.example"
  }
}

resource "tls_locally_signed_cert" "siem" {
  cert_request_pem      = tls_cert_request.siem.cert_request_pem
  ca_private_key_pem    = module.platform.authority_key
  ca_cert_pem           = module.platform.authority
  validity_period_hours = 24 * 90
  early_renewal_hours   = 24 * 30
  set_subject_key_id    = true
  allowed_uses          = ["digital_signature", "server_auth", "client_auth"]
}

resource "aws_ssm_parameter" "siem" {
  provider = aws.security
  for_each = toset(["elastic-password", "kibana-password", "kibana-key", "shipper-password", "certificate", "certificate-key", "authority"])

  name  = "/orvessa-monitoring/${each.key}"
  type  = "SecureString"
  value = local.siem_secrets[each.key]
}

resource "aws_vpc" "security" {
  provider = aws.security

  cidr_block           = "10.60.0.0/24"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "orvessa-monitoring" }
}

resource "aws_default_security_group" "security" {
  provider = aws.security

  vpc_id = aws_vpc.security.id
}

resource "aws_internet_gateway" "security" {
  provider = aws.security

  vpc_id = aws_vpc.security.id

  tags = { Name = "orvessa-monitoring" }
}

resource "aws_subnet" "security" {
  provider = aws.security

  vpc_id            = aws_vpc.security.id
  availability_zone = module.platform.network.zones[0]
  cidr_block        = "10.60.0.0/26"

  tags = { Name = "orvessa-monitoring" }
}

resource "aws_route_table" "security" {
  provider = aws.security

  vpc_id = aws_vpc.security.id

  tags = { Name = "orvessa-monitoring" }
}

resource "aws_route_table_association" "security" {
  provider = aws.security

  subnet_id      = aws_subnet.security.id
  route_table_id = aws_route_table.security.id
}

resource "aws_route" "security_internet" {
  provider = aws.security

  route_table_id         = aws_route_table.security.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.security.id
}

resource "aws_vpc_peering_connection" "monitoring" {
  vpc_id        = module.platform.network.id
  peer_vpc_id   = aws_vpc.security.id
  peer_owner_id = var.security_account_id
  auto_accept   = false

  tags = { Name = "${local.name}-monitoring" }
}

resource "aws_vpc_peering_connection_accepter" "monitoring" {
  provider = aws.security

  vpc_peering_connection_id = aws_vpc_peering_connection.monitoring.id
  auto_accept               = true

  tags = { Name = "${local.name}-monitoring" }
}

resource "aws_route" "to_monitoring" {
  route_table_id            = module.platform.network.node_routes
  destination_cidr_block    = "${local.siem_address}/32"
  vpc_peering_connection_id = aws_vpc_peering_connection_accepter.monitoring.id
}

resource "aws_route" "from_monitoring" {
  provider = aws.security
  for_each = module.platform.network.node_subnets

  route_table_id            = aws_route_table.security.id
  destination_cidr_block    = each.value
  vpc_peering_connection_id = aws_vpc_peering_connection_accepter.monitoring.id
}

resource "aws_security_group" "siem" {
  provider = aws.security

  name        = "orvessa-monitoring-siem"
  description = "Elastic Security: analysts from the lab allowlist, logs from the worker nodes"
  vpc_id      = aws_vpc.security.id
}

resource "aws_security_group_rule" "analysts" {
  provider = aws.security

  type              = "ingress"
  description       = "Kibana from the lab allowlist"
  security_group_id = aws_security_group.siem.id
  protocol          = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_blocks       = local.reachable
}

resource "aws_vpc_security_group_ingress_rule" "shippers" {
  provider = aws.security
  for_each = module.platform.network.node_subnets

  description       = "Logs from the worker nodes in ${each.key}"
  security_group_id = aws_security_group.siem.id
  cidr_ipv4         = each.value
  ip_protocol       = "tcp"
  from_port         = 9200
  to_port           = 9200
}

resource "aws_vpc_security_group_egress_rule" "siem" {
  provider = aws.security

  description       = "Updates, images and AWS services"
  security_group_id = aws_security_group.siem.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

resource "aws_sqs_queue" "logs" {
  provider = aws.security
  for_each = local.log_sources

  name                       = "orvessa-monitoring-${each.key}"
  visibility_timeout_seconds = 300
  message_retention_seconds  = 345600
  sqs_managed_sse_enabled    = true
}

data "aws_iam_policy_document" "queue" {
  for_each = local.log_sources

  statement {
    sid       = "TheLogBucketAnnouncesNewFiles"
    actions   = ["sqs:SendMessage"]
    resources = [aws_sqs_queue.logs[each.key].arn]

    principals {
      type        = "Service"
      identifiers = ["s3.amazonaws.com"]
    }

    condition {
      test     = "ArnEquals"
      variable = "aws:SourceArn"
      values   = [module.archive.bucket.arn]
    }
  }
}

resource "aws_sqs_queue_policy" "logs" {
  provider = aws.security
  for_each = local.log_sources

  queue_url = aws_sqs_queue.logs[each.key].id
  policy    = data.aws_iam_policy_document.queue[each.key].json
}

resource "aws_s3_bucket_notification" "logs" {
  provider = aws.security

  bucket = module.archive.bucket.id

  dynamic "queue" {
    for_each = local.log_sources

    content {
      id            = queue.key
      queue_arn     = aws_sqs_queue.logs[queue.key].arn
      events        = ["s3:ObjectCreated:*"]
      filter_prefix = queue.value
    }
  }

  depends_on = [aws_sqs_queue_policy.logs]
}

data "aws_iam_policy_document" "siem_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "siem" {
  provider = aws.security

  name               = "orvessa-monitoring-siem"
  description        = "Reads the log archive, its own settings and the production cluster's log"
  assume_role_policy = data.aws_iam_policy_document.siem_trust.json
}

data "aws_iam_policy_document" "siem" {
  statement {
    sid       = "ReadTheLogArchive"
    actions   = ["s3:GetObject"]
    resources = ["${module.archive.bucket.arn}/*"]
  }

  statement {
    sid       = "WorkThroughTheQueues"
    actions   = ["sqs:ChangeMessageVisibility", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ReceiveMessage"]
    resources = [for queue in aws_sqs_queue.logs : queue.arn]
  }

  statement {
    sid       = "ReadItsOwnSettings"
    actions   = ["ssm:GetParameter"]
    resources = ["${local.arn}:ssm:${var.region}:${var.security_account_id}:parameter/orvessa-monitoring/*"]
  }

  statement {
    sid       = "ReadTheClusterLogInProduction"
    actions   = ["sts:AssumeRole"]
    resources = [aws_iam_role.log_reader.arn]
  }

  statement {
    sid       = "SayThatThisServerIsReady"
    actions   = ["ssm:UpdateInstanceInformation"]
    resources = ["${local.arn}:ec2:${var.region}:${var.security_account_id}:instance/*"]
  }

  statement {
    sid = "AcceptSessionsOpenedWithAnAwsSignIn"
    actions = [
      "ssmmessages:CreateControlChannel",
      "ssmmessages:CreateDataChannel",
      "ssmmessages:OpenControlChannel",
      "ssmmessages:OpenDataChannel",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "siem" {
  provider = aws.security

  name   = "siem"
  role   = aws_iam_role.siem.id
  policy = data.aws_iam_policy_document.siem.json
}

resource "aws_iam_instance_profile" "siem" {
  provider = aws.security

  name = "orvessa-monitoring-siem"
  role = aws_iam_role.siem.name
}

data "aws_iam_policy_document" "log_reader_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [aws_iam_role.siem.arn]
    }
  }
}

resource "aws_iam_role" "log_reader" {
  name               = "orvessapay-log-reader"
  description        = "Lets the monitoring platform read the logs of the cluster and the firewall"
  assume_role_policy = data.aws_iam_policy_document.log_reader_trust.json
}

data "aws_iam_policy_document" "log_reader" {
  statement {
    sid     = "ReadTheClusterAndFirewallLogs"
    actions = ["logs:DescribeLogStreams", "logs:FilterLogEvents", "logs:GetLogEvents"]
    resources = [
      "${local.arn}:logs:${var.region}:${var.production_account_id}:log-group:${module.platform.cluster_log}:*",
      "${local.arn}:logs:${var.region}:${var.production_account_id}:log-group:${module.platform.firewall_log}:*",
    ]
  }

  statement {
    sid       = "FindTheClusterLog"
    actions   = ["logs:DescribeLogGroups"]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "log_reader" {
  name   = "cluster-log"
  role   = aws_iam_role.log_reader.id
  policy = data.aws_iam_policy_document.log_reader.json
}
