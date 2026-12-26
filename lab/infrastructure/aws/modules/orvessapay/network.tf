resource "aws_vpc" "this" {
  cidr_block           = "10.50.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = var.name }
}

resource "aws_default_security_group" "this" {
  vpc_id = aws_vpc.this.id
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id

  tags = { Name = var.name }
}

resource "aws_subnet" "this" {
  for_each = local.subnets

  vpc_id            = aws_vpc.this.id
  availability_zone = each.value.zone
  cidr_block        = each.value.cidr

  tags = { Name = "${var.name}-${each.key}" }
}

resource "aws_route_table" "this" {
  for_each = toset(["public", "data", "nodes"])

  vpc_id = aws_vpc.this.id

  tags = { Name = "${var.name}-${each.key}" }
}

resource "aws_route_table_association" "this" {
  for_each = local.subnets

  subnet_id      = aws_subnet.this[each.key].id
  route_table_id = aws_route_table.this[each.value.table].id
}

resource "aws_route" "internet" {
  route_table_id         = aws_route_table.this["public"].id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.this.id
}

resource "aws_vpc_endpoint" "storage" {
  vpc_id            = aws_vpc.this.id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.this["nodes"].id]

  tags = { Name = "${var.name}-s3" }
}

resource "aws_flow_log" "this" {
  vpc_id               = aws_vpc.this.id
  traffic_type         = "ALL"
  log_destination_type = "s3"
  log_destination      = "${var.log_bucket.arn}/vpc"
}

resource "aws_security_group" "balancer" {
  name        = "${var.name}-balancer"
  description = "Public entrance of OrvessaPay, open to the lab allowlist only"
  vpc_id      = aws_vpc.this.id
}

resource "aws_security_group_rule" "balancer" {
  type              = "ingress"
  description       = "HTTPS from the lab allowlist"
  security_group_id = aws_security_group.balancer.id
  protocol          = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_blocks       = var.reachable
}

resource "aws_vpc_security_group_ingress_rule" "signed_in" {
  description                  = "HTTPS from the gateway instance, for sessions opened with an AWS sign-in"
  security_group_id            = aws_security_group.balancer.id
  referenced_security_group_id = aws_security_group.egress.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
}

resource "aws_vpc_security_group_egress_rule" "balancer" {
  for_each = local.node_ports

  description                  = "To the ${each.key} port of the gateway on every node"
  security_group_id            = aws_security_group.balancer.id
  referenced_security_group_id = aws_security_group.nodes.id
  ip_protocol                  = "tcp"
  from_port                    = each.value
  to_port                      = each.value
}

resource "aws_security_group" "nodes" {
  name        = "${var.name}-nodes"
  description = "What reaches the worker nodes from outside the cluster"
  vpc_id      = aws_vpc.this.id
}

resource "aws_vpc_security_group_ingress_rule" "nodes" {
  for_each = local.node_ports

  description                  = "The ${each.key} port of the gateway from the load balancer"
  security_group_id            = aws_security_group.nodes.id
  referenced_security_group_id = aws_security_group.balancer.id
  ip_protocol                  = "tcp"
  from_port                    = each.value
  to_port                      = each.value
}

resource "aws_security_group" "database" {
  name        = "${var.name}-database"
  description = "PostgreSQL, reached from the worker nodes only"
  vpc_id      = aws_vpc.this.id
}

resource "aws_vpc_security_group_ingress_rule" "database" {
  description                  = "PostgreSQL from the worker nodes"
  security_group_id            = aws_security_group.database.id
  referenced_security_group_id = aws_security_group.nodes.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}

resource "aws_security_group" "egress" {
  name        = "${var.name}-egress"
  description = "The gateway instance the worker nodes leave through"
  vpc_id      = aws_vpc.this.id
}

resource "aws_vpc_security_group_ingress_rule" "egress" {
  for_each = { for key, subnet in local.subnets : key => subnet.cidr if subnet.table == "nodes" }

  description       = "Outgoing traffic of the worker nodes in ${each.key}"
  security_group_id = aws_security_group.egress.id
  cidr_ipv4         = each.value
  ip_protocol       = "-1"
}

resource "aws_vpc_security_group_egress_rule" "egress" {
  description       = "To the internet on behalf of the worker nodes"
  security_group_id = aws_security_group.egress.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}
