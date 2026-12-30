output "siem" {
  description = "The monitoring server, which each zone peers with and ships its logs to."
  sensitive   = true
  value = {
    instance_id     = aws_instance.siem.id
    private_address = local.siem_address
    public_address  = aws_instance.siem.public_ip
  }
}

output "network" {
  description = "The monitoring network, which each zone peers with."
  sensitive   = true
  value = {
    vpc_id         = aws_vpc.security.id
    cidr           = aws_vpc.security.cidr_block
    route_table_id = aws_route_table.security.id
    security_group = aws_security_group.platform.id
  }
}
