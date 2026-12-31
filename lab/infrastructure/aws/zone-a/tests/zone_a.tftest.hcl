mock_provider "aws" {
  mock_data "aws_servicequotas_service_quota" {
    defaults = { value = 16 }
  }

  mock_data "aws_ami" {
    defaults = { id = "ami-00000000000000000" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::333333333333:role/orvessa-zone-a-mock" }
  }

  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:ap-southeast-5:333333333333:log-group:/orvessa/zone-a/flow" }
  }

  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:ap-southeast-5:333333333333:secret:orvessa-zone-a/forest-administrator-mock" }
  }

  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::orvessa-zone-a-transfer-mock" }
  }
}

mock_provider "aws" {
  alias = "monitoring"

  mock_data "aws_vpc" {
    defaults = { id = "vpc-0123456789abcdef0" }
  }

  mock_data "aws_route_table" {
    defaults = { id = "rtb-0123456789abcdef0" }
  }

  mock_data "aws_security_group" {
    defaults = { id = "sg-0123456789abcdef0" }
  }

  mock_resource "aws_vpc_peering_connection_accepter" {
    defaults = { id = "pcx-0123456789abcdef0" }
  }
}

mock_provider "random" {}

variables {
  zone_a_account_id   = "333333333333"
  image_account_id    = "222222222222"
  security_account_id = "444444444444"
}

run "two_domain_controllers_in_two_sites_from_the_lab_image" {
  command = apply

  assert {
    condition     = { for name, instance in aws_instance.controller : name => instance.private_ip } == { dc01 = "10.10.10.10", dc02 = "10.10.20.10" }
    error_message = "DC01 is in Cyberjaya and DC02 in Johor Bahru, at fixed addresses."
  }

  assert {
    condition     = alltrue([for instance in aws_instance.controller : instance.instance_type == "t3.medium" && instance.metadata_options[0].http_tokens == "required" && instance.root_block_device[0].encrypted])
    error_message = "The approved size, token-only instance metadata and an encrypted disk."
  }

  assert {
    condition     = toset(data.aws_ami.windows.owners) == toset(["222222222222"]) && toset(one(data.aws_ami.windows.filter).values) == toset(["orvessa-windows-server-2025-*"])
    error_message = "The domain controllers start from the lab's own Windows Server 2025 image."
  }
}

run "nothing_outside_the_zone_reaches_it" {
  command = apply

  assert {
    condition     = alltrue([for rule in aws_security_group.controllers.ingress : toset(rule.cidr_blocks) == toset(["10.10.0.0/16"]) || (toset(rule.cidr_blocks) == toset(["10.20.10.0/24"]) && (contains([for port in values(local.trust_ports) : "${port[0]}/${port[1]}"], "${rule.from_port}/${rule.protocol}") || (rule.from_port == 49152 && rule.to_port == 65535)))])
    error_message = "The domain controllers answer the zone's own network, and Sendera's head office only on the forest trust's ports."
  }

  assert {
    condition     = length([for rule in aws_security_group.controllers.ingress : rule if contains(rule.cidr_blocks, "10.20.10.0/24") && contains([9389, 123, 3389], rule.from_port)]) == 0
    error_message = "Sendera reaches neither Active Directory Web Services, time nor Remote Desktop on the corp domain controllers."
  }

  assert {
    condition     = alltrue([for rule in aws_security_group.egress.ingress : alltrue([for cidr in rule.cidr_blocks : contains(["10.10.10.0/24", "10.10.20.0/24"], cidr)])])
    error_message = "The gateway accepts traffic from the sites only."
  }

  assert {
    condition     = aws_flow_log.this.traffic_type == "ALL"
    error_message = "All traffic of the zone is recorded."
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.transfer.restrict_public_buckets && one([for s in data.aws_iam_policy_document.transfer.statement : s.effect if s.sid == "RefuseUnencryptedConnections"]) == "Deny"
    error_message = "The transfer bucket is private and refuses unencrypted connections."
  }
}

run "everything_charged_by_the_hour_carries_the_switch_off_tag" {
  command = apply

  assert {
    condition     = alltrue([for instance in concat(values(aws_instance.controller), [aws_instance.egress]) : instance.tags["lab-switch"] == "zone-a" && instance.root_block_device[0].tags["lab-switch"] == "zone-a"])
    error_message = "Every server and its disk carry lab-switch = zone-a, which the switch-off deletes by."
  }

  assert {
    condition     = aws_secretsmanager_secret.forest.tags["lab-switch"] == "zone-a" && aws_secretsmanager_secret.forest.recovery_window_in_days == 0
    error_message = "The session's secret is deleted at once at switch-off."
  }
}

run "a_quota_too_small_for_the_zone_stops_the_build_before_anything_is_charged" {
  command = plan

  override_data {
    target = data.aws_servicequotas_service_quota.vcpus
    values = { value = 5 }
  }

  expect_failures = [aws_instance.controller]
}

run "the_domain_controllers_ship_their_logs_to_the_monitoring_platform_and_nothing_else_crosses" {
  command = apply

  assert {
    condition     = aws_route.to_monitoring.destination_cidr_block == "10.60.0.10/32" && aws_vpc_peering_connection.monitoring.peer_vpc_id == data.aws_vpc.monitoring.id
    error_message = "The sites reach the monitoring server's address only, over the peering."
  }

  assert {
    condition     = toset([for route in aws_route.from_monitoring : route.destination_cidr_block]) == toset(["10.10.10.0/24", "10.10.20.0/24"])
    error_message = "The monitoring network routes back to the two sites only, not to the gateway's subnet."
  }

  assert {
    condition     = alltrue([for rule in aws_vpc_security_group_ingress_rule.shippers : rule.from_port == 9200 && rule.to_port == 9200 && rule.security_group_id == data.aws_security_group.monitoring.id]) && toset([for rule in aws_vpc_security_group_ingress_rule.shippers : rule.cidr_ipv4]) == toset(["10.10.10.0/24", "10.10.20.0/24"])
    error_message = "Only the two sites may write to Elasticsearch, on 9200."
  }

  assert {
    condition     = length([for rule in aws_security_group.controllers.egress : rule if rule.from_port == 9200 && rule.to_port == 9200 && toset(rule.cidr_blocks) == toset(["10.60.0.10/32"])]) == 1
    error_message = "The domain controllers may open 9200 to the monitoring server and nowhere else."
  }
}
