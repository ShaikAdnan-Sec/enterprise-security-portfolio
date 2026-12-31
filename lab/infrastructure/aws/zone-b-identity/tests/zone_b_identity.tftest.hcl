mock_provider "aws" {
  mock_data "aws_organizations_organization" {
    defaults = {
      accounts = [
        { id = "111111111111", name = "orvessa-management", arn = "arn:aws:organizations::111111111111:account/o-mock/111111111111", email = "lab@example.com", status = "ACTIVE", state = "ACTIVE", joined_method = "CREATED", joined_timestamp = "2026-12-01T00:00:00Z" },
        { id = "333333333333", name = "orvessa-zone-a-datacentre", arn = "arn:aws:organizations::111111111111:account/o-mock/333333333333", email = "lab+a@example.com", status = "ACTIVE", state = "ACTIVE", joined_method = "CREATED", joined_timestamp = "2026-12-29T00:00:00Z" },
        { id = "555555555555", name = "orvessa-zone-b-sendera", arn = "arn:aws:organizations::111111111111:account/o-mock/555555555555", email = "lab+b@example.com", status = "ACTIVE", state = "ACTIVE", joined_method = "CREATED", joined_timestamp = "2026-12-29T00:00:00Z" },
      ]
    }
  }

  mock_data "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::111111111111:role/lab-github-zone-b" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

mock_provider "aws" {
  alias = "zone_b"

  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }

  mock_data "aws_caller_identity" {
    defaults = { account_id = "555555555555" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

mock_provider "aws" {
  alias = "zone_a"
}

run "zone_b_is_built_and_switched_off_in_its_own_account_by_its_own_roles" {
  command = apply

  assert {
    condition     = output.account_id == "555555555555" && local.zone_a == "333333333333"
    error_message = "Zone B's roles live in the zone-b-sendera account, and the link in zone-a-datacentre."
  }

  assert {
    condition     = toset(keys(module.zone_b.role_arns)) == toset(["build", "off"])
    error_message = "Zone B has a build role and a switch-off role, each for its own GitHub identity."
  }
}

run "the_link_is_taken_by_zone_bs_build_only_and_reaches_dc01_only" {
  command = apply

  override_data {
    target = data.aws_iam_role.github["off"]
    values = { arn = "arn:aws:iam::111111111111:role/lab-github-zone-b-off" }
  }

  assert {
    condition     = aws_iam_role.link.name == "lab-zone-a-sendera-link" && aws_iam_role.link.max_session_duration == 3600
    error_message = "The link role has the lab's prefix, which the guardrail protects, and one hour sessions."
  }

  assert {
    condition     = one([for s in data.aws_iam_policy_document.link_trust.statement : one(s.principals).identifiers]) == toset(["arn:aws:iam::111111111111:role/lab-github-zone-b"])
    error_message = "Only Zone B's build identity may take the link role, not its switch-off."
  }

  assert {
    condition     = one([for s in data.aws_iam_policy_document.link.statement : one(s.condition).values if s.sid == "ReachDC01Only"]) == tolist(["DC01"])
    error_message = "Sessions and commands reach DC01 only."
  }

  assert {
    condition     = one([for s in data.aws_iam_policy_document.link.statement : one(s.condition).values if s.sid == "AcceptOnlyZoneBsPeering"]) == tolist(["arn:aws:ec2:ap-southeast-5:555555555555:vpc/*"])
    error_message = "Only a peering asked for from Zone B's account can be accepted."
  }

  assert {
    condition     = one([for s in data.aws_iam_policy_document.link.statement : s.resources if s.sid == "ReadTheCorpForestPassword"]) == toset(["arn:aws:secretsmanager:ap-southeast-5:333333333333:secret:orvessa-zone-a/forest-administrator-??????"])
    error_message = "The link reads the corp forest's password and no other secret."
  }

  assert {
    condition     = alltrue([for s in data.aws_iam_policy_document.link.statement : !anytrue([for a in s.actions : startswith(a, "iam:") || a == "*" || a == "ec2:*" || a == "ssm:*" || a == "s3:*"])])
    error_message = "The link changes nothing in IAM and holds no wildcard over a service."
  }
}
