data "aws_organizations_organization" "current" {}

data "aws_iam_role" "github" {
  for_each = {
    build = "lab-github-zone-c"
    off   = "lab-github-zone-c-off"
  }

  name = each.value
}

locals {
  account_ids   = { for account in data.aws_organizations_organization.current.accounts : trimprefix(account.name, "orvessa-") => account.id }
  administrator = { for name in ["zone-c-prod", "zone-c-staging", "security", "sandbox"] : name => "arn:aws:iam::${local.account_ids[name]}:role/OrganizationAccountAccessRole" }
  trusted       = { for key, role in data.aws_iam_role.github : key => role.arn }
}

module "production" {
  source = "../modules/zone-roles"

  providers = {
    aws = aws.production
  }

  zone              = "zone-c"
  resource_prefix   = "orvessapay"
  trusted_role_arns = local.trusted
}

module "security" {
  source = "../modules/zone-roles"

  providers = {
    aws = aws.security
  }

  zone              = "zone-c"
  resource_prefix   = "orvessa-monitoring"
  trusted_role_arns = local.trusted
}

module "staging" {
  source = "../modules/zone-roles"

  providers = {
    aws = aws.staging
  }

  zone              = "zone-c-staging"
  resource_prefix   = "orvessapay"
  session_user      = "orvessapay-ci"
  trusted_role_arns = local.trusted
}

module "security_staging" {
  source = "../modules/zone-roles"

  providers = {
    aws = aws.security
  }

  zone              = "zone-c-staging"
  resource_prefix   = "orvessa-staging"
  trusted_role_arns = local.trusted
}

module "sandbox" {
  source = "../modules/zone-roles"

  providers = {
    aws = aws.sandbox
  }

  zone              = "zone-c-sandbox"
  resource_prefix   = "sandbox"
  user_path         = "/engineers/"
  trusted_role_arns = local.trusted
}

module "security_sandbox" {
  source = "../modules/zone-roles"

  providers = {
    aws = aws.security
  }

  zone               = "zone-c-sandbox"
  resource_prefix    = "orvessa-sandbox"
  manages_identities = false
  trusted_role_arns  = local.trusted
}
