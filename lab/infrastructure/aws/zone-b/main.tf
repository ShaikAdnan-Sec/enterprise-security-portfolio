locals {
  name    = "orvessa-zone-b"
  network = "10.20.0.0/16"
  hourly  = { lab-switch = "zone-b" }
  kuching = { zone = "${var.region}a", cidr = "10.20.10.0/24", controller = "10.20.10.10" }
  corp = {
    network     = "10.10.0.0/16"
    sites       = ["10.10.10.0/24", "10.10.20.0/24"]
    controllers = ["10.10.10.10/32", "10.10.20.10/32"]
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
  cidr_block        = "10.20.0.0/24"

  tags = { Name = "${local.name}-public" }
}

resource "aws_subnet" "kuching" {
  vpc_id            = aws_vpc.this.id
  availability_zone = local.kuching.zone
  cidr_block        = local.kuching.cidr

  tags = { Name = "${local.name}-kuching" }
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

resource "aws_route_table" "site" {
  vpc_id = aws_vpc.this.id

  tags = { Name = "${local.name}-kuching" }
}

resource "aws_route_table_association" "kuching" {
  subnet_id      = aws_subnet.kuching.id
  route_table_id = aws_route_table.site.id
}

resource "aws_flow_log" "this" {
  log_destination_type = "cloud-watch-logs"
  log_destination      = aws_cloudwatch_log_group.flow.arn
  iam_role_arn         = aws_iam_role.flow.arn
  traffic_type         = "ALL"
  vpc_id               = aws_vpc.this.id
}

resource "aws_cloudwatch_log_group" "flow" {
  name              = "/orvessa/zone-b/flow"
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
      values   = [var.zone_b_account_id]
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
