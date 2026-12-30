data "aws_vpc" "monitoring" {
  provider = aws.monitoring

  tags = { Name = "orvessa-monitoring" }
}

data "aws_route_table" "monitoring" {
  provider = aws.monitoring

  vpc_id = data.aws_vpc.monitoring.id
  tags   = { Name = "orvessa-monitoring" }
}

data "aws_security_group" "monitoring" {
  provider = aws.monitoring

  vpc_id = data.aws_vpc.monitoring.id
  name   = "orvessa-monitoring-platform"
}

resource "aws_vpc_peering_connection" "monitoring" {
  vpc_id        = aws_vpc.this.id
  peer_vpc_id   = data.aws_vpc.monitoring.id
  peer_owner_id = var.security_account_id
  auto_accept   = false

  tags = { Name = "${local.name}-monitoring" }
}

resource "aws_vpc_peering_connection_accepter" "monitoring" {
  provider = aws.monitoring

  vpc_peering_connection_id = aws_vpc_peering_connection.monitoring.id
  auto_accept               = true

  tags = { Name = "${local.name}-monitoring" }
}

resource "aws_route" "to_monitoring" {
  route_table_id            = aws_route_table.sites.id
  destination_cidr_block    = "${local.siem_address}/32"
  vpc_peering_connection_id = aws_vpc_peering_connection_accepter.monitoring.id
}

resource "aws_route" "from_monitoring" {
  provider = aws.monitoring
  for_each = local.sites

  route_table_id            = data.aws_route_table.monitoring.id
  destination_cidr_block    = each.value.cidr
  vpc_peering_connection_id = aws_vpc_peering_connection_accepter.monitoring.id
}

resource "aws_vpc_security_group_ingress_rule" "shippers" {
  provider = aws.monitoring
  for_each = local.sites

  description       = "Logs from the Zone A domain controllers in ${each.key}"
  security_group_id = data.aws_security_group.monitoring.id
  cidr_ipv4         = each.value.cidr
  ip_protocol       = "tcp"
  from_port         = 9200
  to_port           = 9200
}
