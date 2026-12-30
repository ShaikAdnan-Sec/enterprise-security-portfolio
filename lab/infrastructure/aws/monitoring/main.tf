data "aws_partition" "current" {}

locals {
  siem_address = "10.60.0.10"
  arn          = "arn:${data.aws_partition.current.partition}"
  hourly       = { lab-switch = "monitoring" }

  tags = {
    lab-zone    = "shared"
    lab-phase   = "1"
    lab-stack   = "aws-monitoring"
    lab-managed = "terraform"
  }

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
    zone-a-shipper   = random_password.siem["zone-a-shipper"].result
    certificate      = tls_locally_signed_cert.siem.cert_pem
    certificate-key  = tls_private_key.siem.private_key_pem
    authority        = tls_self_signed_cert.authority.cert_pem
  }

  siem_start = templatefile("${path.module}/siem.yaml.tftpl", {
    files  = local.siem_files
    region = var.region
  })
}

resource "random_password" "siem" {
  for_each = toset(["elastic", "kibana", "shipper", "zone-a-shipper", "key"])

  length  = 32
  special = false
}

resource "tls_private_key" "authority" {
  algorithm   = "ECDSA"
  ecdsa_curve = "P256"
}

resource "tls_self_signed_cert" "authority" {
  private_key_pem       = tls_private_key.authority.private_key_pem
  is_ca_certificate     = true
  validity_period_hours = 24 * 365 * 3
  early_renewal_hours   = 24 * 90
  set_subject_key_id    = true
  allowed_uses          = ["cert_signing", "crl_signing"]

  subject {
    common_name  = "Orvessa Monitoring CA"
    organization = "Orvessa Financial Group"
  }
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
  ca_private_key_pem    = tls_private_key.authority.private_key_pem
  ca_cert_pem           = tls_self_signed_cert.authority.cert_pem
  validity_period_hours = 24 * 90
  early_renewal_hours   = 24 * 30
  set_subject_key_id    = true
  allowed_uses          = ["digital_signature", "server_auth", "client_auth"]
}

resource "aws_ssm_parameter" "siem" {
  for_each = toset(["elastic-password", "kibana-password", "kibana-key", "shipper-password", "zone-a-shipper", "certificate", "certificate-key", "authority"])

  name  = "/orvessa-monitoring/${each.key}"
  type  = "SecureString"
  value = local.siem_secrets[each.key]
}

resource "aws_vpc" "security" {
  cidr_block           = "10.60.0.0/24"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "orvessa-monitoring" }
}

resource "aws_default_security_group" "security" {
  vpc_id = aws_vpc.security.id
}

resource "aws_internet_gateway" "security" {
  vpc_id = aws_vpc.security.id

  tags = { Name = "orvessa-monitoring" }
}

resource "aws_subnet" "security" {
  vpc_id            = aws_vpc.security.id
  availability_zone = "${var.region}a"
  cidr_block        = "10.60.0.0/26"

  tags = { Name = "orvessa-monitoring" }
}

resource "aws_route_table" "security" {
  vpc_id = aws_vpc.security.id

  tags = { Name = "orvessa-monitoring" }
}

resource "aws_route_table_association" "security" {
  subnet_id      = aws_subnet.security.id
  route_table_id = aws_route_table.security.id
}

resource "aws_route" "security_internet" {
  route_table_id         = aws_route_table.security.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.security.id
}

resource "aws_security_group" "platform" {
  name        = "orvessa-monitoring-platform"
  description = "Elastic Security: Kibana for the analysts; each zone adds the shippers it peers"
  vpc_id      = aws_vpc.security.id

  tags = { Name = "orvessa-monitoring-platform" }
}

resource "aws_vpc_security_group_ingress_rule" "analysts" {
  count = nonsensitive(length(var.allowlist))

  description       = "Kibana from the lab allowlist"
  security_group_id = aws_security_group.platform.id
  cidr_ipv4         = var.allowlist[count.index]
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_egress_rule" "platform" {
  description       = "Updates, images and AWS services"
  security_group_id = aws_security_group.platform.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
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
  name               = "orvessa-monitoring-siem"
  description        = "Reads its own settings; each zone grants it what it needs to read that zone's logs"
  assume_role_policy = data.aws_iam_policy_document.siem_trust.json
}

data "aws_iam_policy_document" "siem" {
  statement {
    sid       = "ReadItsOwnSettings"
    actions   = ["ssm:GetParameter", "ssm:GetParametersByPath"]
    resources = ["${local.arn}:ssm:${var.region}:${var.security_account_id}:parameter/orvessa-monitoring/*"]
  }

  statement {
    sid       = "SayThatThisServerIsReady"
    actions   = ["ssm:UpdateInstanceInformation"]
    resources = ["${local.arn}:ec2:${var.region}:${var.security_account_id}:instance/*"]
  }

  statement {
    sid       = "AnswerTheBuildsChecks"
    actions   = ["ec2messages:AcknowledgeMessage", "ec2messages:DeleteMessage", "ec2messages:FailMessage", "ec2messages:GetEndpoint", "ec2messages:GetMessages", "ec2messages:SendReply"]
    resources = ["*"]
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
  name   = "siem"
  role   = aws_iam_role.siem.id
  policy = data.aws_iam_policy_document.siem.json
}

resource "aws_iam_instance_profile" "siem" {
  name = "orvessa-monitoring-siem"
  role = aws_iam_role.siem.name
}
