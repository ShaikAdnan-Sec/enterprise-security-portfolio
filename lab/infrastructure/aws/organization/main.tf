locals {
  email_local  = split("@", var.owner_email)[0]
  email_domain = split("@", var.owner_email)[1]

  global_services = [
    "a4b:*",
    "account:*",
    "acm:*",
    "aws-marketplace-management:*",
    "aws-marketplace:*",
    "aws-portal:*",
    "billing:*",
    "budgets:*",
    "ce:*",
    "cloudfront:*",
    "consolidatedbilling:*",
    "cur:*",
    "directconnect:*",
    "ec2:DescribeRegions",
    "ec2:DescribeTransitGateways",
    "ec2:DescribeVpnGateways",
    "fms:*",
    "freetier:*",
    "globalaccelerator:*",
    "health:*",
    "iam:*",
    "importexport:*",
    "invoicing:*",
    "kms:*",
    "networkmanager:*",
    "organizations:*",
    "payments:*",
    "pricing:*",
    "route53-recovery-cluster:*",
    "route53-recovery-control-config:*",
    "route53-recovery-readiness:*",
    "route53:*",
    "route53domains:*",
    "s3:CreateMultiRegionAccessPoint",
    "s3:GetAccountPublic*",
    "s3:ListAllMyBuckets",
    "s3:ListMultiRegionAccessPoints",
    "s3:PutAccountPublic*",
    "shield:*",
    "sts:*",
    "support:*",
    "tax:*",
    "trustedadvisor:*",
    "waf-regional:*",
    "waf:*",
    "wafv2:*",
    "wellarchitected:*",
  ]

  organizational_units = {
    security       = "Security"
    infrastructure = "Infrastructure"
    workloads      = "Workloads"
    sandbox        = "Sandbox"
  }

  workload_units = {
    group      = "Group"
    sendera    = "Sendera"
    orvessapay = "OrvessaPay"
  }

  ou_ids = merge(
    { for key, ou in aws_organizations_organizational_unit.top : key => ou.id },
    { for key, ou in aws_organizations_organizational_unit.workload : key => ou.id },
  )
}

resource "aws_organizations_organization" "this" {
  feature_set = "ALL"

  aws_service_access_principals = [
    "account.amazonaws.com",
    "iam.amazonaws.com",
    "sso.amazonaws.com",
  ]

  enabled_policy_types = [
    "SERVICE_CONTROL_POLICY",
    "TAG_POLICY",
  ]
}

locals {
  accounts = { for key, account in var.accounts : key => account if !contains(var.waiting_accounts, key) }
}

resource "aws_iam_organizations_features" "root_access" {
  enabled_features = [
    "RootCredentialsManagement",
    "RootSessions",
  ]

  depends_on = [aws_organizations_organization.this]
}

resource "aws_organizations_organizational_unit" "top" {
  for_each = local.organizational_units

  name      = each.value
  parent_id = aws_organizations_organization.this.roots[0].id
}

resource "aws_organizations_organizational_unit" "workload" {
  for_each = local.workload_units

  name      = each.value
  parent_id = aws_organizations_organizational_unit.top["workloads"].id
}

resource "aws_organizations_account" "member" {
  for_each = local.accounts

  name                       = "orvessa-${each.key}"
  email                      = "${local.email_local}+orvessa-${each.key}@${local.email_domain}"
  parent_id                  = local.ou_ids[each.value.ou]
  role_name                  = "OrganizationAccountAccessRole"
  iam_user_access_to_billing = "ALLOW"
  close_on_deletion          = true

  tags = {
    lab-zone = each.value.zone
  }

  lifecycle {
    prevent_destroy = true
    ignore_changes  = [role_name, iam_user_access_to_billing]
  }
}

resource "aws_account_region" "home" {
  for_each = local.accounts

  account_id  = aws_organizations_account.member[each.key].id
  region_name = var.region
  enabled     = true
}

data "aws_iam_policy_document" "lab_guardrails" {
  statement {
    sid       = "DenyLeavingOrganization"
    effect    = "Deny"
    actions   = ["organizations:LeaveOrganization"]
    resources = ["*"]
  }

  statement {
    sid       = "DenyRootUser"
    effect    = "Deny"
    actions   = ["*"]
    resources = ["*"]

    condition {
      test     = "StringLike"
      variable = "aws:PrincipalArn"
      values   = ["arn:aws:iam::*:root"]
    }
  }

  statement {
    sid         = "DenyUnapprovedRegions"
    effect      = "Deny"
    not_actions = local.global_services
    resources   = ["*"]

    condition {
      test     = "StringNotEquals"
      variable = "aws:RequestedRegion"
      values   = var.allowed_regions
    }
  }

  statement {
    sid       = "DenyLargeInstances"
    effect    = "Deny"
    actions   = ["ec2:RunInstances"]
    resources = ["arn:aws:ec2:*:*:instance/*"]

    condition {
      test     = "StringNotLike"
      variable = "ec2:InstanceType"
      values   = var.allowed_instance_types
    }
  }

  statement {
    sid       = "DenyLargeDatabases"
    effect    = "Deny"
    actions   = ["rds:CreateDBInstance", "rds:ModifyDBInstance", "rds:CreateDBCluster"]
    resources = ["*"]

    condition {
      test     = "StringNotLike"
      variable = "rds:DatabaseClass"
      values   = var.allowed_db_instance_classes
    }
  }

  statement {
    sid    = "DenyFixedCostNetworking"
    effect = "Deny"
    actions = [
      "ec2:CreateNatGateway",
      "ec2:CreateTransitGateway",
      "ec2:CreateTransitGatewayVpcAttachment",
    ]
    resources = ["*"]
  }

  statement {
    sid    = "DenyChangesToLabRoles"
    effect = "Deny"
    actions = [
      "iam:AttachRolePolicy",
      "iam:DeleteRole",
      "iam:DeleteRolePermissionsBoundary",
      "iam:DeleteRolePolicy",
      "iam:DetachRolePolicy",
      "iam:PutRolePermissionsBoundary",
      "iam:PutRolePolicy",
      "iam:UpdateAssumeRolePolicy",
      "iam:UpdateRole",
      "iam:UpdateRoleDescription",
    ]
    resources = [
      "arn:aws:iam::*:role/lab-*",
      "arn:aws:iam::*:role/OrganizationAccountAccessRole",
    ]

    condition {
      test     = "ArnNotLike"
      variable = "aws:PrincipalArn"
      values   = ["arn:aws:iam::*:role/OrganizationAccountAccessRole"]
    }
  }

  statement {
    sid    = "DenyLongTermCommitments"
    effect = "Deny"
    actions = [
      "ec2:AllocateHosts",
      "ec2:PurchaseHostReservation",
      "ec2:PurchaseReservedInstancesOffering",
      "rds:PurchaseReservedDBInstancesOffering",
      "savingsplans:CreateSavingsPlan",
    ]
    resources = ["*"]
  }
}

resource "aws_organizations_policy" "lab_guardrails" {
  name        = "lab-guardrails"
  description = "Lab safety and cost limits. Not part of the Orvessa control set under assessment."
  type        = "SERVICE_CONTROL_POLICY"
  content     = data.aws_iam_policy_document.lab_guardrails.minified_json

  depends_on = [aws_organizations_organization.this]
}

resource "aws_organizations_policy_attachment" "lab_guardrails" {
  policy_id = aws_organizations_policy.lab_guardrails.id
  target_id = aws_organizations_organization.this.roots[0].id
}

resource "aws_organizations_policy" "lab_tags" {
  name        = "lab-tags"
  description = "Standard cost allocation tags for lab resources. Reported, not enforced."
  type        = "TAG_POLICY"

  content = jsonencode({
    tags = {
      lab-zone = {
        tag_key   = { "@@assign" = "lab-zone" }
        tag_value = { "@@assign" = ["shared", "a", "b", "c", "d"] }
      }
      lab-phase = {
        tag_key = { "@@assign" = "lab-phase" }
      }
    }
  })

  depends_on = [aws_organizations_organization.this]
}

resource "aws_organizations_policy_attachment" "lab_tags" {
  policy_id = aws_organizations_policy.lab_tags.id
  target_id = aws_organizations_organization.this.roots[0].id
}

resource "aws_budgets_budget" "account" {
  for_each = local.accounts

  name         = "orvessa-${each.key}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(each.value.budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "LinkedAccount"
    values = [aws_organizations_account.member[each.key].id]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alert_email]
  }
}
