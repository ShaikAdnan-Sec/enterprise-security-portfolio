data "aws_partition" "current" {}

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  name      = "orvessapay-prod"
  suffix    = substr(sha256(var.production_account_id), 0, 8)
  zones     = slice(data.aws_availability_zones.available.names, 0, 2)
  reachable = distinct(concat(var.allowlist, var.runner))
  arn       = "arn:${data.aws_partition.current.partition}"

  tags = {
    lab-zone    = "c"
    lab-phase   = "1"
    lab-stack   = "aws-zone-c"
    lab-managed = "terraform"
  }

  cluster_log = "/aws/eks/${local.name}/cluster"

  hourly = { lab-switch = "zone-c" }

  node_ports = {
    public = 30443
    health = 30080
  }

  subnets = merge(
    { for index, zone in local.zones : "public-${index + 1}" => { zone = zone, cidr = cidrsubnet("10.50.0.0/16", 8, index), table = "public" } },
    { for index, zone in local.zones : "data-${index + 1}" => { zone = zone, cidr = cidrsubnet("10.50.0.0/16", 8, index + 8), table = "data" } },
    { for index, zone in local.zones : "nodes-${index + 1}" => { zone = zone, cidr = cidrsubnet("10.50.0.0/16", 4, index + 1), table = "nodes" } },
  )

  subnet_ids = { for table in ["public", "data", "nodes"] : table => [for key, subnet in local.subnets : aws_subnet.production[key].id if subnet.table == table] }
}
