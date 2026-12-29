mock_provider "aws" {
  mock_data "aws_organizations_organization" {
    defaults = {
      accounts = [
        { id = "111111111111", name = "orvessa-management", arn = "arn:aws:organizations::111111111111:account/o-mock/111111111111", email = "lab@example.com", status = "ACTIVE", state = "ACTIVE", joined_method = "CREATED", joined_timestamp = "2026-12-01T00:00:00Z" },
        { id = "333333333333", name = "orvessa-zone-a-datacentre", arn = "arn:aws:organizations::111111111111:account/o-mock/333333333333", email = "lab+a@example.com", status = "ACTIVE", state = "ACTIVE", joined_method = "CREATED", joined_timestamp = "2026-12-29T00:00:00Z" },
      ]
    }
  }

  mock_data "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::111111111111:role/lab-github-zone-a" }
  }
}

mock_provider "aws" {
  alias = "zone_a"

  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }

  mock_data "aws_caller_identity" {
    defaults = { account_id = "333333333333" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

run "zone_a_is_built_and_switched_off_in_its_own_account_by_its_own_roles" {
  command = apply

  assert {
    condition     = local.account_id == "333333333333"
    error_message = "Zone A's roles live in the zone-a-datacentre account."
  }

  assert {
    condition     = toset(keys(module.zone_a.role_arns)) == toset(["build", "off"])
    error_message = "Zone A has a build role and a switch-off role, each for its own GitHub identity."
  }
}
