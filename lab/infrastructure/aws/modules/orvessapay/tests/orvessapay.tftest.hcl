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
    defaults = { arn = "arn:aws:wafv2:ap-southeast-5:111111111111:regional/webacl/orvessapay-test/00000000-0000-0000-0000-000000000000" }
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

mock_provider "tls" {}

variables {
  name               = "orvessapay-test"
  region             = "ap-southeast-5"
  account_id         = "111111111111"
  suffix             = "00000000"
  domain             = "orvessapay.example"
  network            = "10.77.0.0/16"
  trail              = "orvessapay-test"
  log_bucket         = { id = "orvessa-logs-mock", arn = "arn:aws:s3:::orvessa-logs-mock" }
  reachable          = ["203.0.113.10/32", "203.0.113.11/32"]
  kubernetes_version = "1.37"
  nodes              = { type = "t3.large", count = 2 }
  database_class     = "db.t4g.micro"
  switch             = "zone-test"
  tags               = { lab-zone = "c" }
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

  assert {
    condition     = aws_eks_pod_identity_association.pod["support-assistant"].service_account == "support-assistant" && aws_iam_role.pod["support-assistant"].name == "orvessapay-support-assistant"
    error_message = "The support assistant asks the model with its own AWS identity."
  }

  assert {
    condition     = length(data.aws_iam_policy_document.support_assistant.statement) == 1 && data.aws_iam_policy_document.support_assistant.statement[0].actions == toset(["bedrock:InvokeModel"]) && data.aws_iam_policy_document.support_assistant.statement[0].resources == toset(["arn:aws:bedrock:ap-southeast-1::foundation-model/anthropic.claude-sonnet-5"])
    error_message = "The assistant may ask one model in Singapore and do nothing else in AWS."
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

run "only_the_allowlist_reaches_the_zone" {
  command = apply

  assert {
    condition     = nonsensitive(toset(aws_security_group_rule.balancer.cidr_blocks) == toset(var.reachable) && toset(aws_eks_cluster.this.vpc_config[0].public_access_cidrs) == toset(var.reachable))
    error_message = "Nothing but the allowlist may reach the load balancer and the cluster."
  }

  assert {
    condition     = !aws_db_instance.this.publicly_accessible && aws_vpc_security_group_ingress_rule.database.cidr_ipv4 == null
    error_message = "The database has no public address and no address range that reaches it."
  }

  assert {
    condition     = alltrue([for rule in aws_vpc_security_group_ingress_rule.egress : startswith(rule.cidr_ipv4, "10.77.")])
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

run "everything_charged_by_the_hour_carries_the_tag_the_switch_off_needs" {
  command = apply

  assert {
    condition     = alltrue([for tags in [aws_instance.egress.tags, aws_instance.egress.root_block_device[0].tags, aws_eks_cluster.this.tags, aws_eks_node_group.this.tags, aws_db_instance.this.tags, aws_lb.this.tags] : tags["lab-switch"] == "zone-test"])
    error_message = "The switch-off identity may delete only what carries its own lab-switch."
  }

  assert {
    condition     = alltrue([for specification in aws_launch_template.nodes.tag_specifications : specification.tags["lab-switch"] == "zone-test"])
    error_message = "Worker nodes and their disks need the tag too."
  }
}

run "sizes_and_support_follow_the_settings" {
  command = apply

  assert {
    condition     = output.sizes == { nodes = "2 x t3.large", database = "db.t4g.micro", gateway = "t4g.nano" } && aws_eks_node_group.this.scaling_config[0].max_size == 2
    error_message = "What is charged by the hour must be what the environment asked for."
  }

  assert {
    condition     = !aws_db_instance.this.multi_az && aws_eks_cluster.this.upgrade_policy[0].support_type == "STANDARD"
    error_message = "One database instance and standard support were approved."
  }
}

run "nothing_blocks_an_unattended_switch_off" {
  command = apply

  assert {
    condition     = !aws_eks_cluster.this.deletion_protection && !aws_db_instance.this.deletion_protection && aws_db_instance.this.skip_final_snapshot && !aws_lb.this.enable_deletion_protection
    error_message = "Deletion protection or a final snapshot would keep the zone charging after its session."
  }
}

run "activity_is_logged_to_the_security_account" {
  command = apply

  assert {
    condition     = aws_cloudtrail.this.is_multi_region_trail && aws_cloudtrail.this.s3_bucket_name == "orvessa-logs-mock" && aws_cloudtrail.this.enable_log_file_validation && contains(aws_eks_cluster.this.enabled_cluster_log_types, "audit")
    error_message = "The environment keeps a validated trail and the cluster's audit log."
  }
}

run "every_subnet_lies_in_the_network_the_environment_asked_for" {
  command = apply

  assert {
    condition     = aws_vpc.this.cidr_block == var.network && length(aws_subnet.this) == 6 && alltrue([for subnet in aws_subnet.this : cidrhost("${cidrhost(subnet.cidr_block, 0)}/16", 0) == cidrhost(var.network, 0)])
    error_message = "The network and its subnets come from the same setting."
  }

  assert {
    condition     = strcontains(aws_instance.egress.user_data, var.network)
    error_message = "The gateway instance forwards for this network and no other."
  }

  assert {
    condition     = output.database.range == "10.77.8.0/23" && toset([for key, subnet in aws_subnet.this : subnet.cidr_block if startswith(key, "data")]) == toset(cidrsubnets(output.database.range, 1, 1))
    error_message = "The range the pods may reach is exactly the database's subnets."
  }
}

run "without_the_setting_there_is_no_firewall" {
  command = apply

  assert {
    condition     = length(aws_wafv2_web_acl.this) == 0 && length(aws_wafv2_web_acl_association.this) == 0 && output.firewall == null && output.firewall_log == null
    error_message = "Only an environment that asks for the firewall gets one."
  }
}

run "sc84_the_firewall_has_the_managed_rules_and_no_rate_limit" {
  command = apply

  variables {
    firewall = true
  }

  assert {
    condition     = aws_wafv2_web_acl.this[0].scope == "REGIONAL" && length(aws_wafv2_web_acl.this[0].default_action[0].allow) == 1 && aws_wafv2_web_acl.this[0].tags["lab-switch"] == "zone-test"
    error_message = "The firewall lets through what no rule blocks, and the switch-off may delete it."
  }

  assert {
    condition     = toset([for rule in aws_wafv2_web_acl.this[0].rule : rule.statement[0].managed_rule_group_statement[0].name if length(rule.statement[0].managed_rule_group_statement) > 0]) == toset(["AWSManagedRulesCommonRuleSet", "AWSManagedRulesKnownBadInputsRuleSet", "AWSManagedRulesSQLiRuleSet"]) && alltrue([for rule in aws_wafv2_web_acl.this[0].rule : rule.statement[0].managed_rule_group_statement[0].vendor_name == "AWS" && length(rule.override_action[0].none) == 1 if length(rule.statement[0].managed_rule_group_statement) > 0])
    error_message = "AWS's common rules, known bad inputs and SQL injection rules block what they match, as the company's IT states."
  }

  assert {
    condition     = flatten([for rule in aws_wafv2_web_acl.this[0].rule : [for override in rule.statement[0].managed_rule_group_statement[0].rule_action_override : "${override.name}:${length(override.action_to_use[0].count)}"] if length(rule.statement[0].managed_rule_group_statement) > 0]) == ["SizeRestrictions_BODY:1"]
    error_message = "Only the body size rule only counts, because identity documents of up to 10 MB are uploaded through the API."
  }

  assert {
    condition = one([for rule in aws_wafv2_web_acl.this[0].rule : {
      after_the_common_rules = rule.priority > 10 && rule.priority < 20
      blocks                 = length(rule.action[0].block) == 1
      label                  = rule.statement[0].and_statement[0].statement[0].label_match_statement[0].key
      except                 = rule.statement[0].and_statement[0].statement[1].not_statement[0].statement[0].byte_match_statement[0].search_string
      exactly                = rule.statement[0].and_statement[0].statement[1].not_statement[0].statement[0].byte_match_statement[0].positional_constraint
    } if rule.name == "large-bodies-outside-document-uploads"]) == { after_the_common_rules = true, blocks = true, label = "awswaf:managed:aws:core-rule-set:SizeRestrictions_Body", except = "/v1/kyc/documents", exactly = "EXACTLY" }
    error_message = "A body over 8 KB, which the managed rules inspect only in part, is refused everywhere except where documents are uploaded."
  }

  assert {
    condition     = alltrue([for rule in aws_wafv2_web_acl.this[0].rule : length(rule.statement[0].rate_based_statement) == 0]) && length(aws_wafv2_web_acl.this[0].rule) == 4
    error_message = "SC-84: no rule limits how fast a client may send."
  }

  assert {
    condition     = aws_wafv2_web_acl_association.this[0].resource_arn == aws_lb.this.arn && toset(aws_wafv2_web_acl_logging_configuration.this[0].log_destination_configs) == toset([aws_cloudwatch_log_group.firewall[0].arn])
    error_message = "The firewall stands in front of the load balancer and logs every request."
  }

  assert {
    condition     = aws_cloudwatch_log_group.firewall[0].name == "aws-waf-logs-orvessapay-test" && output.firewall_log == aws_cloudwatch_log_group.firewall[0].name && aws_cloudwatch_log_group.firewall[0].retention_in_days == 365
    error_message = "AWS WAF logs only to a group whose name starts with aws-waf-logs-, kept for a year like the other logs."
  }
}

run "an_environment_built_before_the_firewall" {
  command   = apply
  state_key = "before-the-firewall"
}

run "a_refresh_before_the_firewall_exists_can_read_every_output" {
  command   = plan
  state_key = "before-the-firewall"

  plan_options {
    mode = refresh-only
  }

  variables {
    firewall = true
  }

  assert {
    condition     = output.firewall_log == "aws-waf-logs-orvessapay-test"
    error_message = "The name of the firewall's log is known before the firewall exists."
  }
}

run "the_release_bucket_is_private_and_only_the_build_role_changes_it" {
  command = plan

  assert {
    condition     = alltrue([aws_s3_bucket_public_access_block.releases.block_public_acls, aws_s3_bucket_public_access_block.releases.ignore_public_acls, aws_s3_bucket_public_access_block.releases.block_public_policy, aws_s3_bucket_public_access_block.releases.restrict_public_buckets])
    error_message = "The release bucket must be closed to the public."
  }

  assert {
    condition     = one([for statement in data.aws_iam_policy_document.releases.statement : statement if statement.sid == "OnlyTheBuildRoleChangesReleases"]).effect == "Deny" && contains(one(one([for statement in data.aws_iam_policy_document.releases.statement : statement if statement.sid == "OnlyTheBuildRoleChangesReleases"]).condition).values, "arn:aws:iam::${var.account_id}:role/lab-${var.switch}-build")
    error_message = "Only the zone's build role may put or delete a release."
  }

  assert {
    condition     = one(aws_s3_bucket_versioning.releases.versioning_configuration).status == "Enabled" && one(one(aws_s3_bucket_server_side_encryption_configuration.releases.rule).apply_server_side_encryption_by_default).sse_algorithm == "AES256"
    error_message = "Every release must be kept as a version and encrypted."
  }
}

run "the_gateway_starts_from_an_ubuntu_image_a_week_old_at_least" {
  command = plan

  assert {
    condition     = alltrue([for day in range(0, 7) : !anytrue([for image in one(data.aws_ami.ubuntu.filter).values : strcontains(image, "-server-${formatdate("YYYYMMDD", timeadd(plantimestamp(), "-${24 * day}h"))}")])])
    error_message = "The gateway instance must not start from an Ubuntu image published in the last seven days."
  }

  assert {
    condition     = contains(one(data.aws_ami.ubuntu.filter).values, "ubuntu/images/hvm-ssd-gp3/ubuntu-*-26.04-arm64-server-${formatdate("YYYYMMDD", timeadd(plantimestamp(), "-168h"))}*") && length(one(data.aws_ami.ubuntu.filter).values) == 57
    error_message = "The gateway instance takes the newest Ubuntu image from seven days to nine weeks old."
  }
}
