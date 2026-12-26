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

  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::mock-logs" }
  }
}

mock_provider "tls" {}

variables {
  staging_account_id  = "111111111111"
  security_account_id = "222222222222"
  allowlist           = ["203.0.113.10/32", "203.0.113.11/32"]
}

run "staging_is_production_at_half_the_nodes" {
  command = apply

  assert {
    condition     = module.platform.sizes == { nodes = "1 x t3.large", database = "db.t4g.micro", gateway = "t4g.nano" }
    error_message = "One t3.large node, one db.t4g.micro and one t4g.nano gateway are what staging's price is stated for."
  }

  assert {
    condition     = module.platform.cluster_name == "orvessapay-staging" && alltrue([for cidr in values(module.platform.network.node_subnets) : startswith(cidr, "10.51.")])
    error_message = "Staging has its own name and a network that does not overlap production's."
  }
}

run "staging_has_its_own_switch" {
  command = apply

  assert {
    condition     = local.hourly["lab-switch"] == "zone-c-staging"
    error_message = "Switching production off must not touch staging, nor the other way round."
  }
}

run "the_build_machine_is_let_in_and_taken_out_with_one_variable" {
  command = apply

  variables {
    runner = ["198.51.100.7/32"]
  }

  assert {
    condition     = nonsensitive(toset(local.reachable) == toset(concat(var.allowlist, ["198.51.100.7/32"])))
    error_message = "The build machine must reach staging while it works."
  }
}

run "whole_ranges_are_refused" {
  command = plan

  variables {
    allowlist = ["0.0.0.0/0"]
  }

  expect_failures = [var.allowlist]
}
