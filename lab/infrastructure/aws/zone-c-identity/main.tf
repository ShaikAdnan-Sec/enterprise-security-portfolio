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

data "aws_partition" "current" {}

data "aws_iam_role" "assistant_tests" {
  name = "lab-github-zone-c-assistant"
}

data "aws_iam_policy_document" "assistant_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [data.aws_iam_role.assistant_tests.arn]
    }
  }
}

data "aws_iam_policy_document" "assistant_model" {
  statement {
    sid       = "AskTheModelInSingapore"
    actions   = ["bedrock:InvokeModel"]
    resources = ["arn:${data.aws_partition.current.partition}:bedrock:ap-southeast-1::foundation-model/anthropic.claude-sonnet-5"]
  }
}

resource "aws_iam_role" "assistant_tests" {
  provider = aws.staging

  name                 = "lab-zone-c-staging-assistant"
  description          = "Asks the support assistant's model for its live tests and can do nothing else"
  assume_role_policy   = data.aws_iam_policy_document.assistant_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy" "assistant_model" {
  provider = aws.staging

  name   = "ask-the-model"
  role   = aws_iam_role.assistant_tests.id
  policy = data.aws_iam_policy_document.assistant_model.json
}
