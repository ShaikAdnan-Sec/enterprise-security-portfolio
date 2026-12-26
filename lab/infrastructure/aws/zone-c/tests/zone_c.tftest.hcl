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

run "sc30_a_pod_can_pass_the_administrator_role_to_a_new_function" {
  command = apply

  assert {
    condition     = contains(data.aws_iam_policy_document.notifications.statement[0].actions, "lambda:CreateFunction") && one(data.aws_iam_policy_document.notifications.statement[1].actions) == "iam:PassRole"
    error_message = "SC-30 needs the right to create a function and pass it a role."
  }

  assert {
    condition     = one(data.aws_iam_policy_document.notifications.statement[1].resources) == "arn:aws:iam::111111111111:role/orvessapay-*" && length(data.aws_iam_policy_document.notifications.statement[1].condition) == 0
    error_message = "SC-30 needs the pass to reach every OrvessaPay role, with no condition."
  }

  assert {
    condition     = aws_iam_role_policy_attachment.platform["AdministratorAccess"].role == "orvessapay-platform-automation" && contains(one(data.aws_iam_policy_document.service_trust["platform-automation"].statement[0].principals).identifiers, "lambda.amazonaws.com")
    error_message = "SC-30 needs a privileged role that a function can run as."
  }

  assert {
    condition     = aws_eks_pod_identity_association.pod["notifications"].service_account == "notifications"
    error_message = "SC-30 is reached from the notifications pod."
  }
}

run "sc31_exports_are_readable_without_signing_in_from_the_allowlist_only" {
  command = apply

  assert {
    condition     = !aws_s3_bucket_public_access_block.kyc["exports"].block_public_policy && !aws_s3_bucket_public_access_block.kyc["exports"].restrict_public_buckets
    error_message = "SC-31 needs the block on public access to be off for the exports."
  }

  assert {
    condition     = one(data.aws_iam_policy_document.kyc["exports"].statement[1].principals).type == "*" && contains(data.aws_iam_policy_document.kyc["exports"].statement[1].actions, "s3:GetObject")
    error_message = "SC-31 needs anyone to be able to read the exports."
  }

  assert {
    condition     = nonsensitive(toset(one(data.aws_iam_policy_document.kyc["exports"].statement[1].condition).values) == toset(["203.0.113.10/32", "203.0.113.11/32"])) && one(data.aws_iam_policy_document.kyc["exports"].statement[1].condition).variable == "aws:SourceIp"
    error_message = "The lab's safety rule needs the exports to be readable from the allowlist only."
  }

  assert {
    condition     = length(data.aws_iam_policy_document.kyc["documents"].statement) == 1 && aws_s3_bucket_public_access_block.kyc["documents"].block_public_policy
    error_message = "The documents themselves stay private."
  }
}

run "the_build_machine_is_let_in_and_taken_out_with_one_variable" {
  command = apply

  variables {
    runner = ["198.51.100.7/32"]
  }

  assert {
    condition     = nonsensitive(contains(aws_security_group_rule.balancer.cidr_blocks, "198.51.100.7/32") && contains(aws_eks_cluster.production.vpc_config[0].public_access_cidrs, "198.51.100.7/32"))
    error_message = "The build machine must reach the load balancer and the cluster while it works."
  }
}

run "only_the_allowlist_reaches_the_zone" {
  command = apply

  assert {
    condition     = nonsensitive(toset(aws_security_group_rule.balancer.cidr_blocks) == toset(var.allowlist) && toset(aws_eks_cluster.production.vpc_config[0].public_access_cidrs) == toset(var.allowlist))
    error_message = "Nothing but the allowlist may reach the load balancer and the cluster."
  }

  assert {
    condition     = !aws_db_instance.production.publicly_accessible && aws_vpc_security_group_ingress_rule.database.cidr_ipv4 == null
    error_message = "The database has no public address and no address range that reaches it."
  }

  assert {
    condition     = alltrue([for rule in aws_vpc_security_group_ingress_rule.egress : startswith(rule.cidr_ipv4, "10.50.")])
    error_message = "The gateway instance serves the worker nodes only."
  }

  assert {
    condition     = aws_vpc_security_group_ingress_rule.signed_in.cidr_ipv4 == null && aws_vpc_security_group_ingress_rule.signed_in.from_port == 443 && aws_vpc_security_group_ingress_rule.signed_in.to_port == 443
    error_message = "The way in with an AWS sign-in leads from the gateway instance to HTTPS, not from an address range."
  }
}

run "pods_cannot_borrow_the_identity_of_their_node" {
  command = apply

  assert {
    condition     = aws_launch_template.nodes.metadata_options[0].http_tokens == "required" && aws_launch_template.nodes.metadata_options[0].http_put_response_hop_limit == 1
    error_message = "The answer of the metadata service must not travel further than the node."
  }
}

run "whole_ranges_are_refused" {
  command = plan

  variables {
    allowlist = ["0.0.0.0/0"]
  }

  expect_failures = [var.allowlist]
}

run "everything_charged_by_the_hour_carries_the_tag_the_switch_off_needs" {
  command = apply

  assert {
    condition     = alltrue([for tags in [aws_instance.egress.tags, aws_instance.egress.root_block_device[0].tags, aws_eks_cluster.production.tags, aws_eks_node_group.production.tags, aws_db_instance.production.tags, aws_lb.production.tags, aws_instance.siem.tags, aws_instance.siem.root_block_device[0].tags] : tags["lab-switch"] == "zone-c"])
    error_message = "The switch-off identity may delete only what carries lab-switch = zone-c."
  }

  assert {
    condition     = alltrue([for specification in aws_launch_template.nodes.tag_specifications : specification.tags["lab-switch"] == "zone-c"])
    error_message = "Worker nodes and their disks need the tag too."
  }
}

run "sizes_are_the_ones_whose_price_was_approved" {
  command = apply

  assert {
    condition     = aws_eks_node_group.production.instance_types == tolist(["t3.large"]) && aws_eks_node_group.production.scaling_config[0].max_size == 2 && aws_instance.egress.instance_type == "t4g.nano"
    error_message = "Two t3.large nodes and one t4g.nano gateway were approved."
  }

  assert {
    condition     = aws_db_instance.production.instance_class == "db.t4g.micro" && !aws_db_instance.production.multi_az && aws_eks_cluster.production.upgrade_policy[0].support_type == "STANDARD"
    error_message = "One db.t4g.micro and standard support were approved."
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

run "nothing_blocks_an_unattended_switch_off" {
  command = apply

  assert {
    condition     = !aws_eks_cluster.production.deletion_protection && !aws_db_instance.production.deletion_protection && aws_db_instance.production.skip_final_snapshot && !aws_lb.production.enable_deletion_protection
    error_message = "Deletion protection or a final snapshot would keep the zone charging after its session."
  }
}

run "production_activity_is_logged_to_the_security_account" {
  command = apply

  assert {
    condition     = aws_cloudtrail.production.is_multi_region_trail && aws_cloudtrail.production.enable_log_file_validation && contains(aws_eks_cluster.production.enabled_cluster_log_types, "audit")
    error_message = "Production keeps a validated trail and the cluster's audit log."
  }
}
