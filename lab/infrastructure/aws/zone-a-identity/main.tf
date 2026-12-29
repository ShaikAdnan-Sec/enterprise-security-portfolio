data "aws_organizations_organization" "current" {}

data "aws_iam_role" "github" {
  for_each = {
    build = "lab-github-zone-a"
    off   = "lab-github-zone-a-off"
  }

  name = each.value
}

locals {
  account_id = one([for account in data.aws_organizations_organization.current.accounts : account.id if account.name == "orvessa-zone-a-datacentre"])
}

module "zone_a" {
  source = "../modules/zone-roles"

  providers = {
    aws = aws.zone_a
  }

  zone              = "zone-a"
  resource_prefix   = "orvessa-zone-a"
  deletes_secrets   = true
  trusted_role_arns = { for key, role in data.aws_iam_role.github : key => role.arn }
}
