mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["ap-southeast-5a", "ap-southeast-5b", "ap-southeast-5c"] }
  }

  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }

  mock_data "aws_ami" {
    defaults = { id = "ami-00000000000000000" }
  }

  mock_data "aws_eks_addon_version" {
    defaults = { version = "v1.0.0-eksbuild.1" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::111111111111:role/orvessapay-mock" }
  }

  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::mock" }
  }

  mock_resource "aws_acm_certificate" {
    defaults = { arn = "arn:aws:acm:ap-southeast-5:111111111111:certificate/mock" }
  }

  mock_resource "aws_wafv2_web_acl" {
    defaults = { arn = "arn:aws:wafv2:ap-southeast-5:111111111111:regional/webacl/orvessapay-prod/00000000-0000-0000-0000-000000000000" }
  }

  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:ap-southeast-5:111111111111:log-group:mock" }
  }

  mock_resource "aws_lb" {
    defaults = { arn = "arn:aws:elasticloadbalancing:ap-southeast-5:111111111111:loadbalancer/app/mock/0" }
  }

  mock_resource "aws_lb_target_group" {
    defaults = { arn = "arn:aws:elasticloadbalancing:ap-southeast-5:111111111111:targetgroup/mock/0" }
  }

  mock_resource "aws_launch_template" {
    defaults = { id = "lt-00000000000000000", latest_version = 1 }
  }

  mock_resource "aws_eks_cluster" {
    defaults = { vpc_config = { cluster_security_group_id = "sg-0" } }
  }

  mock_resource "aws_eks_node_group" {
    defaults = { resources = [{ autoscaling_groups = [{ name = "mock" }], remote_access_security_group_id = "" }] }
  }

  mock_resource "aws_db_instance" {
    defaults = { master_user_secret = [{ secret_arn = "arn:aws:secretsmanager:ap-southeast-5:111111111111:secret:mock", kms_key_id = "", secret_status = "active" }] }
  }
}

mock_provider "aws" {
  alias = "security"

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_data "aws_vpc" {
    defaults = { id = "vpc-0123456789abcdef0" }
  }

  mock_data "aws_route_table" {
    defaults = { id = "rtb-0123456789abcdef0" }
  }

  mock_data "aws_security_group" {
    defaults = { id = "sg-0123456789abcdef0" }
  }

  mock_data "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::444444444444:role/orvessa-monitoring-siem", name = "orvessa-monitoring-siem" }
  }

  mock_data "aws_instance" {
    defaults = { public_ip = "192.0.2.10" }
  }

  mock_data "aws_ssm_parameter" {
    defaults = { value = "mock" }
  }

  mock_data "aws_ami" {
    defaults = { id = "ami-00000000000000000" }
  }

  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::mock-logs" }
  }

  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::222222222222:role/orvessa-monitoring-siem" }
  }

  mock_resource "aws_sqs_queue" {
    defaults = { arn = "arn:aws:sqs:ap-southeast-5:222222222222:mock", url = "https://sqs.ap-southeast-5.amazonaws.com/222222222222/mock" }
  }

  mock_resource "aws_vpc_peering_connection_accepter" {
    defaults = { id = "pcx-00000000000000000" }
  }
}

mock_provider "tls" {}

mock_provider "random" {}

variables {
  production_account_id = "111111111111"
  security_account_id   = "222222222222"
  allowlist             = ["203.0.113.10/32", "203.0.113.11/32"]
}

run "the_build_machine_is_let_in_and_taken_out_with_one_variable" {
  command = apply

  variables {
    runner = ["198.51.100.7/32"]
  }

  assert {
    condition     = nonsensitive(toset(local.reachable) == toset(concat(var.allowlist, ["198.51.100.7/32"]))) && toset([for rule in aws_vpc_security_group_ingress_rule.runner : rule.cidr_ipv4]) == toset(["198.51.100.7/32"])
    error_message = "The build machine must reach the zone while it works."
  }
}

run "only_the_allowlist_is_let_in_otherwise" {
  command = apply

  assert {
    condition     = nonsensitive(toset(local.reachable) == toset(var.allowlist)) && length(aws_vpc_security_group_ingress_rule.runner) == 0
    error_message = "Nothing but the allowlist is handed to the platform, and the monitoring platform keeps no build machine."
  }
}

run "whole_ranges_are_refused" {
  command = plan

  variables {
    allowlist = ["0.0.0.0/0"]
  }

  expect_failures = [var.allowlist]
}

run "sizes_and_the_switch_off_tag_are_the_approved_ones" {
  command = apply

  assert {
    condition     = module.platform.network.range == "10.50.0.0/16"
    error_message = "Production keeps the network it was built with."
  }

  assert {
    condition     = module.platform.sizes == { nodes = "2 x t3.large", database = "db.t4g.micro", gateway = "t4g.nano" }
    error_message = "Two t3.large nodes, one db.t4g.micro and one t4g.nano gateway were approved."
  }

  assert {
    condition     = output.firewall != null && module.platform.firewall_log == "aws-waf-logs-orvessapay-prod"
    error_message = "Production's API sits behind the firewall that OrvessaPay's IT states, and its log reaches the monitoring platform."
  }

  assert {
    condition     = local.hourly["lab-switch"] == "zone-c"
    error_message = "The switch-off identity may delete only what carries lab-switch = zone-c."
  }
}

run "zone_c_ships_its_logs_to_the_monitoring_platform_and_brings_nothing_of_it" {
  command = apply

  assert {
    condition     = alltrue([for rule in aws_vpc_security_group_ingress_rule.shippers : startswith(rule.cidr_ipv4, "10.50.") && rule.from_port == 9200 && rule.to_port == 9200 && rule.security_group_id == data.aws_security_group.monitoring.id])
    error_message = "Only Zone C's worker nodes may write to Elasticsearch, through the monitoring platform's own security group."
  }

  assert {
    condition     = toset(keys(local.sources)) == toset(["TRAIL_QUEUE", "FLOW_QUEUE", "BALANCER_QUEUE", "CLUSTER_LOG_GROUP", "FIREWALL_LOG_GROUP", "READER_ROLE"]) && aws_ssm_parameter.sources.name == "/orvessa-monitoring/sources/zone-c"
    error_message = "Zone C tells the platform where its six sources are, in the parameter the server reads when it starts."
  }

  assert {
    condition     = aws_iam_role_policy.zone_c_sources.role == "orvessa-monitoring-siem" && aws_vpc_peering_connection.monitoring.peer_vpc_id == data.aws_vpc.monitoring.id
    error_message = "Zone C grants the platform's role what it needs to read Zone C's logs, and peers with the platform's network."
  }

  assert {
    condition     = nonsensitive(output.monitoring.authority) == "mock" && output.monitoring.private_address == "10.60.0.10"
    error_message = "The cluster's shippers trust the platform's own authority and write to its fixed address."
  }
}

