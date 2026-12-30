data "aws_organizations_organization" "current" {}

data "aws_iam_role" "github" {
  for_each = {
    zone-a-build = "lab-github-zone-a"
    zone-a-off   = "lab-github-zone-a-off"
    zone-c-build = "lab-github-zone-c"
    zone-c-off   = "lab-github-zone-c-off"
  }

  name = each.value
}

locals {
  account_id = one([for account in data.aws_organizations_organization.current.accounts : account.id if account.name == "orvessa-security"])
  trusted = {
    build = [data.aws_iam_role.github["zone-a-build"].arn, data.aws_iam_role.github["zone-c-build"].arn]
    off   = [data.aws_iam_role.github["zone-a-off"].arn, data.aws_iam_role.github["zone-c-off"].arn]
  }
}

module "monitoring" {
  source = "../modules/zone-roles"

  providers = {
    aws = aws.security
  }

  zone            = "monitoring"
  resource_prefix = "orvessa-monitoring"
  trusted_role_arns = {
    build = local.trusted.build[0]
    off   = local.trusted.off[0]
  }
  more_trusted_role_arns = {
    build = slice(local.trusted.build, 1, length(local.trusted.build))
    off   = slice(local.trusted.off, 1, length(local.trusted.off))
  }
}
