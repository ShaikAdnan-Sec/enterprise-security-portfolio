data "aws_vpc" "corp" {
  provider = aws.zone_a

  tags = { Name = "orvessa-zone-a" }
}

data "aws_route_table" "corp" {
  provider = aws.zone_a

  vpc_id = data.aws_vpc.corp.id
  tags   = { Name = "orvessa-zone-a-sites" }
}

resource "aws_vpc_peering_connection" "corp" {
  vpc_id        = aws_vpc.this.id
  peer_vpc_id   = data.aws_vpc.corp.id
  peer_owner_id = var.zone_a_account_id
  auto_accept   = false

  tags = { Name = "${local.name}-corp" }

  lifecycle {
    precondition {
      condition     = data.aws_vpc.corp.cidr_block == local.corp.network
      error_message = "Zone A's network is not where Sendera's trust expects it."
    }
  }
}

resource "aws_vpc_peering_connection_accepter" "corp" {
  provider = aws.zone_a

  vpc_peering_connection_id = aws_vpc_peering_connection.corp.id
  auto_accept               = true

  tags = { Name = "${local.name}-corp" }
}

resource "aws_route" "to_corp" {
  for_each = toset(local.corp.controllers)

  route_table_id            = aws_route_table.site.id
  destination_cidr_block    = each.value
  vpc_peering_connection_id = aws_vpc_peering_connection_accepter.corp.id
}

resource "aws_route" "from_corp" {
  provider = aws.zone_a

  route_table_id            = data.aws_route_table.corp.id
  destination_cidr_block    = local.kuching.cidr
  vpc_peering_connection_id = aws_vpc_peering_connection_accepter.corp.id
}
