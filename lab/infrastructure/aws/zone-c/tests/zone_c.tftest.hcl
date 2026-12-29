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
    condition     = nonsensitive(toset(local.reachable) == toset(concat(var.allowlist, ["198.51.100.7/32"])) && contains(aws_security_group_rule.analysts.cidr_blocks, "198.51.100.7/32"))
    error_message = "The build machine must reach the zone while it works."
  }
}

run "only_the_allowlist_is_let_in_otherwise" {
  command = apply

  assert {
    condition     = nonsensitive(toset(local.reachable) == toset(var.allowlist))
    error_message = "Nothing but the allowlist is handed to the platform."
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
    condition     = alltrue([for tags in [aws_instance.siem.tags, aws_instance.siem.root_block_device[0].tags] : tags["lab-switch"] == "zone-c"]) && local.hourly["lab-switch"] == "zone-c"
    error_message = "The switch-off identity may delete only what carries lab-switch = zone-c."
  }
}

run "monitoring_is_reached_by_analysts_and_worker_nodes_only" {
  command = apply

  assert {
    condition     = aws_instance.siem.instance_type == "t3.xlarge" && aws_instance.siem.root_block_device[0].volume_size == 100
    error_message = "One t3.xlarge with 100 GB was approved."
  }

  assert {
    condition     = nonsensitive(toset(aws_security_group_rule.analysts.cidr_blocks) == toset(var.allowlist)) && aws_security_group_rule.analysts.from_port == 443
    error_message = "Kibana is open to the allowlist only."
  }

  assert {
    condition     = alltrue([for rule in aws_vpc_security_group_ingress_rule.shippers : startswith(rule.cidr_ipv4, "10.50.") && rule.from_port == 9200 && rule.to_port == 9200])
    error_message = "Only the worker nodes may write to Elasticsearch."
  }

  assert {
    condition     = length(aws_instance.siem.user_data_base64) < 16384
    error_message = "EC2 accepts at most 16 KB of start-up instructions."
  }

  assert {
    condition     = alltrue([for name in ["elastic", "kibana", "shipper", "key"] : !strcontains(local.siem_start, nonsensitive(random_password.siem[name].result))]) && alltrue([for parameter in aws_ssm_parameter.siem : parameter.type == "SecureString"])
    error_message = "Passwords are read from the parameter store, never put in the start-up instructions."
  }
}

run "the_monitoring_server_starts_from_an_ubuntu_image_a_week_old_at_least" {
  command = plan

  assert {
    condition     = alltrue([for day in range(0, 7) : !anytrue([for image in one(data.aws_ami.ubuntu.filter).values : strcontains(image, "-server-${formatdate("YYYYMMDD", timeadd(plantimestamp(), "-${24 * day}h"))}")])])
    error_message = "The monitoring server must not start from an Ubuntu image published in the last seven days."
  }

  assert {
    condition     = contains(one(data.aws_ami.ubuntu.filter).values, "ubuntu/images/hvm-ssd-gp3/ubuntu-*-26.04-amd64-server-${formatdate("YYYYMMDD", timeadd(plantimestamp(), "-168h"))}*") && length(one(data.aws_ami.ubuntu.filter).values) == 57
    error_message = "The monitoring server takes the newest Ubuntu image from seven days to nine weeks old."
  }
}
