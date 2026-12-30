locals {
  siem_address = "10.60.0.10"

  log_sources = {
    trail    = "AWSLogs/${var.production_account_id}/CloudTrail/"
    flow     = "vpc/"
    balancer = "balancer/"
  }

  sources = {
    TRAIL_QUEUE        = aws_sqs_queue.logs["trail"].url
    FLOW_QUEUE         = aws_sqs_queue.logs["flow"].url
    BALANCER_QUEUE     = aws_sqs_queue.logs["balancer"].url
    CLUSTER_LOG_GROUP  = "${local.arn}:logs:${var.region}:${var.production_account_id}:log-group:${module.platform.cluster_log}:*"
    FIREWALL_LOG_GROUP = "${local.arn}:logs:${var.region}:${var.production_account_id}:log-group:${module.platform.firewall_log}:*"
    READER_ROLE        = aws_iam_role.log_reader.arn
  }
}

data "aws_vpc" "monitoring" {
  provider = aws.security

  tags = { Name = "orvessa-monitoring" }
}

data "aws_route_table" "monitoring" {
  provider = aws.security

  vpc_id = data.aws_vpc.monitoring.id
  tags   = { Name = "orvessa-monitoring" }
}

data "aws_security_group" "monitoring" {
  provider = aws.security

  vpc_id = data.aws_vpc.monitoring.id
  name   = "orvessa-monitoring-platform"
}

data "aws_iam_role" "siem" {
  provider = aws.security

  name = "orvessa-monitoring-siem"
}

data "aws_instance" "siem" {
  provider = aws.security

  filter {
    name   = "tag:Name"
    values = ["orvessa-monitoring-siem"]
  }

  filter {
    name   = "instance-state-name"
    values = ["pending", "running"]
  }
}

data "aws_ssm_parameter" "siem" {
  provider = aws.security
  for_each = toset(["elastic-password", "shipper-password", "authority"])

  name = "/orvessa-monitoring/${each.key}"
}

resource "aws_ssm_parameter" "authority" {
  name        = "/orvessapay/authority"
  description = "The lab authority that signed OrvessaPay's gateway certificate, which the way in verifies it with"
  type        = "SecureString"
  value       = module.platform.authority
}

resource "aws_ssm_parameter" "sources" {
  provider = aws.security

  name        = "/orvessa-monitoring/sources/zone-c"
  description = "What the monitoring platform collects from Zone C, read when its server starts"
  type        = "SecureString"
  value       = jsonencode(local.sources)
}

resource "aws_vpc_peering_connection" "monitoring" {
  vpc_id        = module.platform.network.id
  peer_vpc_id   = data.aws_vpc.monitoring.id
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

  route_table_id            = data.aws_route_table.monitoring.id
  destination_cidr_block    = each.value
  vpc_peering_connection_id = aws_vpc_peering_connection_accepter.monitoring.id
}

resource "aws_vpc_security_group_ingress_rule" "shippers" {
  provider = aws.security
  for_each = module.platform.network.node_subnets

  description       = "Logs from the Zone C worker nodes in ${each.key}"
  security_group_id = data.aws_security_group.monitoring.id
  cidr_ipv4         = each.value
  ip_protocol       = "tcp"
  from_port         = 9200
  to_port           = 9200
}

resource "aws_vpc_security_group_ingress_rule" "runner" {
  provider = aws.security
  count    = nonsensitive(length(var.runner))

  description       = "Kibana from the Zone C build machine while it tests"
  security_group_id = data.aws_security_group.monitoring.id
  cidr_ipv4         = var.runner[count.index]
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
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

data "aws_iam_policy_document" "zone_c_sources" {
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
    sid       = "ReadTheClusterLogInProduction"
    actions   = ["sts:AssumeRole"]
    resources = [aws_iam_role.log_reader.arn]
  }
}

resource "aws_iam_role_policy" "zone_c_sources" {
  provider = aws.security

  name   = "zone-c-sources"
  role   = data.aws_iam_role.siem.name
  policy = data.aws_iam_policy_document.zone_c_sources.json
}

data "aws_iam_policy_document" "log_reader_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [data.aws_iam_role.siem.arn]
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

removed {
  from = aws_vpc.security

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_default_security_group.security

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_internet_gateway.security

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_subnet.security

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_route_table.security

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_route_table_association.security

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_route.security_internet

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_iam_role.siem

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_iam_role_policy.siem

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_iam_instance_profile.siem

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_ssm_parameter.siem

  lifecycle {
    destroy = false
  }
}

removed {
  from = aws_instance.siem

  lifecycle {
    destroy = false
  }
}
