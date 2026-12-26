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

  mock_resource "aws_iam_user" {
    defaults = { arn = "arn:aws:iam::111111111111:user/orvessapay-mock" }
  }

  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::111111111111:policy/orvessapay-mock" }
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

mock_provider "random" {}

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
    condition     = module.platform.cluster_name == "orvessapay-staging" && module.platform.network.range == "10.51.0.0/16" && alltrue([for cidr in values(module.platform.network.node_subnets) : startswith(cidr, "10.51.")])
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

run "sc29_the_committed_key_belongs_to_a_user_who_may_do_nothing" {
  command = apply

  assert {
    condition     = aws_iam_access_key.developer.user == "orvessapay-wallet-dev" && aws_iam_user.developer.permissions_boundary == aws_iam_policy.outside_the_scenario.arn
    error_message = "SC-29 needs a working key whose user is held back by the boundary."
  }

  assert {
    condition     = length(data.aws_iam_policy_document.outside_the_scenario.statement) == 1 && data.aws_iam_policy_document.outside_the_scenario.statement[0].effect == "Deny" && one(data.aws_iam_policy_document.outside_the_scenario.statement[0].actions) == "*"
    error_message = "The boundary denies everything."
  }
}

run "sc60_the_pipeline_has_a_key_that_does_not_expire" {
  command = apply

  assert {
    condition     = aws_iam_access_key.pipeline.user == "orvessapay-ci" && nonsensitive(toset(keys(output.pipeline_key))) == toset(["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"])
    error_message = "SC-60 needs a stored key for the pipeline."
  }

  assert {
    condition     = one(aws_eks_access_policy_association.pipeline.access_scope).type == "namespace" && toset(one(aws_eks_access_policy_association.pipeline.access_scope).namespaces) == toset(["orvessapay"])
    error_message = "The pipeline works in the platform's namespace only."
  }

  assert {
    condition     = alltrue([for statement in data.aws_iam_policy_document.pipeline.statement : contains(["SignInToTheRegistry", "FindTheGatewayInstance"], statement.sid) || !contains(statement.resources, "*")])
    error_message = "Only what AWS cannot limit to a resource is allowed on all of them."
  }
}

run "the_pipeline_reaches_the_cluster_through_the_gateway_instance_only" {
  command = apply

  assert {
    condition     = aws_vpc_security_group_ingress_rule.tunnel.cidr_ipv4 == null && aws_vpc_security_group_ingress_rule.tunnel.from_port == 443 && module.platform.access.gateway_name == "orvessapay-staging-egress"
    error_message = "The cluster's API opens to the gateway instance's group, never to an address range."
  }
}

run "images_do_not_pile_up" {
  command = apply

  assert {
    condition     = length(aws_ecr_repository.service) == 9 && alltrue([for policy in aws_ecr_lifecycle_policy.service : jsondecode(policy.policy).rules[0].selection.countNumber == 1])
    error_message = "Images are deleted a day after they were pushed."
  }

  assert {
    condition     = alltrue([for repository in aws_ecr_repository.service : repository.image_tag_mutability == "IMMUTABLE"])
    error_message = "Nobody replaces an image under a tag that is in use."
  }
}
