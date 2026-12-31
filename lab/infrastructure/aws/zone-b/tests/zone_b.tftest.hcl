mock_provider "aws" {
  mock_data "aws_servicequotas_service_quota" {
    defaults = { value = 16 }
  }

  mock_data "aws_ami" {
    defaults = { id = "ami-00000000000000000", name = "orvessa-windows-server-2025-202612290600" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::555555555555:role/orvessa-zone-b-mock" }
  }

  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:ap-southeast-5:555555555555:log-group:/orvessa/zone-b/flow" }
  }

  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:ap-southeast-5:555555555555:secret:orvessa-zone-b/mock" }
  }

  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::orvessa-zone-b-transfer-mock" }
  }
}

mock_provider "aws" {
  alias = "zone_a"

  mock_data "aws_vpc" {
    defaults = { id = "vpc-0123456789abcdef0", cidr_block = "10.10.0.0/16" }
  }

  mock_data "aws_route_table" {
    defaults = { id = "rtb-0123456789abcdef0" }
  }

  mock_resource "aws_vpc_peering_connection_accepter" {
    defaults = { id = "pcx-0123456789abcdef0" }
  }
}

mock_provider "random" {}

variables {
  zone_b_account_id = "555555555555"
  zone_a_account_id = "333333333333"
  image_account_id  = "222222222222"
}

run "sdc01_in_kuching_from_the_frozen_lab_image" {
  command = apply

  assert {
    condition     = aws_instance.sdc01.private_ip == "10.20.10.10" && aws_instance.sdc01.subnet_id == aws_subnet.kuching.id
    error_message = "SDC01 is in Kuching head office at a fixed address."
  }

  assert {
    condition     = aws_instance.sdc01.instance_type == "t3.medium" && aws_instance.sdc01.metadata_options[0].http_tokens == "required" && aws_instance.sdc01.root_block_device[0].encrypted
    error_message = "The approved size, token-only instance metadata and an encrypted disk."
  }

  assert {
    condition     = toset(data.aws_ami.sendera.owners) == toset(["222222222222"]) && toset(one(data.aws_ami.sendera.filter).values) == toset(["orvessa-windows-server-2025-20261229*"])
    error_message = "SC-25: Sendera's servers start from the lab's Windows Server 2025 image of 2026-12-29 and nothing newer."
  }
}

run "a_newer_image_is_never_taken_by_accident" {
  command = plan

  variables {
    sendera_image = "orvessa-windows-server-2025-*"
  }

  expect_failures = [var.sendera_image]
}

run "nothing_outside_head_office_and_the_corp_domain_controllers_reaches_sdc01" {
  command = apply

  assert {
    condition     = alltrue([for rule in aws_security_group.controller.ingress : alltrue([for cidr in rule.cidr_blocks : contains(["10.20.0.0/16", "10.10.10.10/32", "10.10.20.10/32"], cidr)])])
    error_message = "SDC01 answers head office and the corp domain controllers only."
  }

  assert {
    condition     = length([for rule in aws_security_group.controller.ingress : rule if contains(rule.cidr_blocks, "10.10.10.10/32") && contains([9389, 123, 3389], rule.from_port)]) == 0
    error_message = "The corp side reaches SDC01 on the forest trust's ports only."
  }

  assert {
    condition     = alltrue([for rule in aws_security_group.egress.ingress : toset(rule.cidr_blocks) == toset(["10.20.10.0/24"])])
    error_message = "The gateway forwards head office's traffic only."
  }

  assert {
    condition     = aws_flow_log.this.traffic_type == "ALL"
    error_message = "All traffic of the zone is recorded, as the lab's own safety record."
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.transfer.restrict_public_buckets && one([for s in data.aws_iam_policy_document.transfer.statement : s.effect if s.sid == "RefuseUnencryptedConnections"]) == "Deny"
    error_message = "The transfer bucket is private and refuses unencrypted connections."
  }
}

run "sc27_nothing_reaches_the_monitoring_platform" {
  command = apply

  assert {
    condition     = length([for rule in aws_security_group.controller.egress : rule if contains(rule.cidr_blocks, "10.60.0.10/32") || rule.from_port == 9200]) == 0
    error_message = "SC-27: Sendera has no central logging, so SDC01 ships nothing to Elastic Security."
  }

  assert {
    condition     = toset([for route in aws_route.to_corp : route.destination_cidr_block]) == toset(["10.10.10.0/24", "10.10.20.0/24"])
    error_message = "Head office routes to the corp domain controllers' subnets only, and to no monitoring network."
  }
}

run "the_peering_joins_head_office_and_the_corp_domain_controllers_and_nothing_else" {
  command = apply

  assert {
    condition     = aws_vpc_peering_connection.corp.peer_owner_id == "333333333333" && aws_vpc_peering_connection.corp.peer_vpc_id == data.aws_vpc.corp.id && !aws_vpc_peering_connection.corp.auto_accept
    error_message = "Zone B asks Zone A's network for a peering, which Zone A's side accepts."
  }

  assert {
    condition     = aws_route.from_corp.destination_cidr_block == "10.20.10.0/24" && aws_route.from_corp.route_table_id == data.aws_route_table.corp.id
    error_message = "Zone A routes back to Kuching head office only, not to the gateway's subnet."
  }
}

run "a_zone_a_network_elsewhere_stops_the_build" {
  command = plan

  override_data {
    target = data.aws_vpc.corp
    values = { id = "vpc-0123456789abcdef0", cidr_block = "10.99.0.0/16" }
  }

  expect_failures = [aws_vpc_peering_connection.corp]
}

run "everything_charged_by_the_hour_carries_the_switch_off_tag" {
  command = apply

  assert {
    condition     = alltrue([for instance in [aws_instance.sdc01, aws_instance.egress] : instance.tags["lab-switch"] == "zone-b" && instance.root_block_device[0].tags["lab-switch"] == "zone-b"])
    error_message = "Every server and its disk carry lab-switch = zone-b, which the switch-off deletes by."
  }

  assert {
    condition     = alltrue([for secret in aws_secretsmanager_secret.session : secret.tags["lab-switch"] == "zone-b" && secret.recovery_window_in_days == 0])
    error_message = "The session's secrets are deleted at once at switch-off."
  }

  assert {
    condition     = toset(keys(aws_secretsmanager_secret.session)) == toset(["forest", "trust", "local-administrator", "probe"])
    error_message = "Each session makes the forest's, the trust's, the shared local administrator's and the trust probe's password."
  }
}

run "a_quota_too_small_for_the_zone_stops_the_build_before_anything_is_charged" {
  command = plan

  override_data {
    target = data.aws_servicequotas_service_quota.vcpus
    values = { value = 8 }
  }

  expect_failures = [aws_instance.sdc01]
}
