data "aws_partition" "current" {}

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  zones        = slice(data.aws_availability_zones.available.names, 0, 2)
  arn          = "arn:${data.aws_partition.current.partition}"
  cluster_log  = "/aws/eks/${var.name}/cluster"
  hourly       = { lab-switch = var.switch }
  firewall_log = "aws-waf-logs-${var.name}"

  node_ports = {
    public = 30443
    health = 30080
  }

  subnets = merge(
    { for index, zone in local.zones : "public-${index + 1}" => { zone = zone, cidr = cidrsubnet(var.network, 8, index), table = "public" } },
    { for index, zone in local.zones : "data-${index + 1}" => { zone = zone, cidr = cidrsubnet(var.network, 8, index + 8), table = "data" } },
    { for index, zone in local.zones : "nodes-${index + 1}" => { zone = zone, cidr = cidrsubnet(var.network, 4, index + 1), table = "nodes" } },
  )

  subnet_ids = { for table in ["public", "data", "nodes"] : table => [for key, subnet in local.subnets : aws_subnet.this[key].id if subnet.table == table] }
}
