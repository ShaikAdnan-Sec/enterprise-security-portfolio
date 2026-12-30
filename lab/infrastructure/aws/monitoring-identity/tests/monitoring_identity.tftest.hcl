mock_provider "aws" {
  mock_data "aws_organizations_organization" {
    defaults = {
      accounts = [
        { id = "111111111111", name = "orvessa-management", arn = "arn:aws:organizations::111111111111:account/o-mock/111111111111", email = "lab@example.com", status = "ACTIVE", state = "ACTIVE", joined_method = "CREATED", joined_timestamp = "2026-12-01T00:00:00Z" },
        { id = "444444444444", name = "orvessa-security", arn = "arn:aws:organizations::111111111111:account/o-mock/444444444444", email = "lab+s@example.com", status = "ACTIVE", state = "ACTIVE", joined_method = "CREATED", joined_timestamp = "2026-12-01T00:00:00Z" },
      ]
    }
  }
}

mock_provider "aws" {
  alias = "security"

  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }

  mock_data "aws_caller_identity" {
    defaults = { account_id = "444444444444" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

override_data {
  target = data.aws_iam_role.github["zone-a-build"]
  values = { arn = "arn:aws:iam::111111111111:role/lab-github-zone-a" }
}

override_data {
  target = data.aws_iam_role.github["zone-a-off"]
  values = { arn = "arn:aws:iam::111111111111:role/lab-github-zone-a-off" }
}

override_data {
  target = data.aws_iam_role.github["zone-c-build"]
  values = { arn = "arn:aws:iam::111111111111:role/lab-github-zone-c" }
}

override_data {
  target = data.aws_iam_role.github["zone-c-off"]
  values = { arn = "arn:aws:iam::111111111111:role/lab-github-zone-c-off" }
}

run "the_monitoring_platform_is_built_and_switched_off_in_the_security_account_by_either_zone" {
  command = plan

  assert {
    condition     = local.account_id == "444444444444"
    error_message = "The monitoring roles live in the security account."
  }


  assert {
    condition     = toset(local.trusted.build) == toset(["arn:aws:iam::111111111111:role/lab-github-zone-a", "arn:aws:iam::111111111111:role/lab-github-zone-c"])
    error_message = "Both zones' build roles, and nothing else, may build the monitoring platform."
  }

  assert {
    condition     = toset(local.trusted.off) == toset(["arn:aws:iam::111111111111:role/lab-github-zone-a-off", "arn:aws:iam::111111111111:role/lab-github-zone-c-off"])
    error_message = "Both zones' off roles, and nothing else, may switch the monitoring platform off."
  }
}
