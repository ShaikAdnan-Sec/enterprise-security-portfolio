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

mock_provider "random" {}

variables {
  zone_a_account_id = "333333333333"
  image_account_id  = "222222222222"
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
    condition     = alltrue([for rule in aws_security_group.controllers.ingress : toset(rule.cidr_blocks) == toset(["10.10.0.0/16"])])
    error_message = "The domain controllers answer the zone's own network only."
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
