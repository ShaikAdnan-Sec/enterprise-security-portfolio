locals {
  name         = "orvessa-zone-a"
  network      = "10.10.0.0/16"
  siem_address = "10.60.0.10"
  hourly       = { lab-switch = "zone-a" }
  sendera      = "10.20.10.10/32"
  trust_ports  = { dns-tcp = [53, "tcp"], dns-udp = [53, "udp"], kerberos-tcp = [88, "tcp"], kerberos-udp = [88, "udp"], rpc = [135, "tcp"], ldap-tcp = [389, "tcp"], ldap-udp = [389, "udp"], smb = [445, "tcp"], kpasswd-tcp = [464, "tcp"], kpasswd-udp = [464, "udp"], ldaps = [636, "tcp"], gc = [3268, "tcp"], gcs = [3269, "tcp"] }
  sites = {
    cyberjaya   = { zone = "${var.region}a", cidr = "10.10.10.0/24", controller = "10.10.10.10" }
    johor-bahru = { zone = "${var.region}b", cidr = "10.10.20.0/24", controller = "10.10.20.10" }
  }
}

resource "aws_vpc" "this" {
  cidr_block           = local.network
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = local.name }
}

resource "aws_default_security_group" "this" {
  vpc_id = aws_vpc.this.id
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id

  tags = { Name = local.name }
}

resource "aws_subnet" "public" {
  vpc_id            = aws_vpc.this.id
  availability_zone = "${var.region}a"
  cidr_block        = "10.10.0.0/24"

  tags = { Name = "${local.name}-public" }
}

resource "aws_subnet" "site" {
  for_each = local.sites

  vpc_id            = aws_vpc.this.id
  availability_zone = each.value.zone
  cidr_block        = each.value.cidr

  tags = { Name = "${local.name}-${each.key}" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }

  tags = { Name = "${local.name}-public" }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

resource "aws_route_table" "sites" {
  vpc_id = aws_vpc.this.id

  tags = { Name = "${local.name}-sites" }
}

resource "aws_route_table_association" "site" {
  for_each = local.sites

  subnet_id      = aws_subnet.site[each.key].id
  route_table_id = aws_route_table.sites.id
}

resource "aws_flow_log" "this" {
  log_destination_type = "cloud-watch-logs"
  log_destination      = aws_cloudwatch_log_group.flow.arn
  iam_role_arn         = aws_iam_role.flow.arn
  traffic_type         = "ALL"
  vpc_id               = aws_vpc.this.id
}

resource "aws_cloudwatch_log_group" "flow" {
  name              = "/orvessa/zone-a/flow"
  retention_in_days = 365
}

data "aws_iam_policy_document" "flow_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["vpc-flow-logs.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.zone_a_account_id]
    }
  }
}

resource "aws_iam_role" "flow" {
  name               = "${local.name}-flow-logs"
  assume_role_policy = data.aws_iam_policy_document.flow_trust.json
}

data "aws_iam_policy_document" "flow" {
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
    resources = ["${aws_cloudwatch_log_group.flow.arn}:*"]
  }
}

resource "aws_iam_role_policy" "flow" {
  name   = "flow-logs"
  role   = aws_iam_role.flow.id
  policy = data.aws_iam_policy_document.flow.json
}
