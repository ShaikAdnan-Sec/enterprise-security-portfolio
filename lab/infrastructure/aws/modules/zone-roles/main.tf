data "aws_partition" "current" {}

data "aws_caller_identity" "current" {}

locals {
  iam   = "arn:${data.aws_partition.current.partition}:iam::${data.aws_caller_identity.current.account_id}"
  users = concat(var.session_user == null ? [] : ["${local.iam}:user/${var.resource_prefix}-*"], var.user_path == null ? [] : ["${local.iam}:user${var.user_path}*"])
}

data "aws_iam_policy_document" "trust" {
  for_each = var.trusted_role_arns

  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = concat([each.value], var.more_trusted_role_arns[each.key])
    }
  }
}

resource "aws_iam_role" "this" {
  for_each = var.trusted_role_arns

  name                 = "lab-${var.zone}-${each.key}"
  description          = each.key == "build" ? "Builds ${var.zone} in this account" : "Deletes what ${var.zone} is charged for by the hour${var.session_user == null ? "" : " and the keys of ${var.session_user}"}, and nothing else"
  assume_role_policy   = data.aws_iam_policy_document.trust[each.key].json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "build" {
  role       = aws_iam_role.this["build"].name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/PowerUserAccess"
}

data "aws_iam_policy_document" "build" {
  statement {
    sid       = "ReadIdentities"
    actions   = ["iam:Get*", "iam:List*"]
    resources = ["*"]
  }

  dynamic "statement" {
    for_each = var.manages_identities ? [var.resource_prefix] : []

    content {
      sid     = "ManageTheZonesOwnIdentities"
      actions = ["iam:*"]
      resources = concat([
        "${local.iam}:role/${statement.value}-*",
        "${local.iam}:policy/${statement.value}-*",
        "${local.iam}:instance-profile/${statement.value}-*",
      ], local.users)
    }
  }

  statement {
    sid       = "LetServicesCreateTheirRoles"
    actions   = ["iam:CreateServiceLinkedRole"]
    resources = ["${local.iam}:role/aws-service-role/*"]
  }
}

resource "aws_iam_role_policy" "build" {
  name   = "own-identities"
  role   = aws_iam_role.this["build"].id
  policy = data.aws_iam_policy_document.build.json
}

data "aws_iam_policy_document" "off" {
  statement {
    sid = "SeeWhatIsRunning"
    actions = [
      "ec2:DescribeAddresses",
      "ec2:DescribeInstances",
      "ec2:DescribeNatGateways",
      "ec2:DescribeVolumes",
      "ec2:DescribeVpcEndpoints",
      "eks:DescribeCluster",
      "eks:DescribeNodegroup",
      "eks:ListClusters",
      "eks:ListNodegroups",
      "elasticloadbalancing:DescribeLoadBalancers",
      "elasticloadbalancing:DescribeTags",
      "rds:DescribeDBInstances",
      "rds:ListTagsForResource",
      "wafv2:ListWebACLs",
    ]
    resources = ["*"]
  }

  statement {
    sid = "DeleteWhatTheZoneIsChargedForByTheHour"
    actions = [
      "ec2:DeleteVolume",
      "ec2:ReleaseAddress",
      "ec2:TerminateInstances",
      "eks:DeleteCluster",
      "eks:DeleteNodegroup",
      "elasticloadbalancing:DeleteLoadBalancer",
      "rds:DeleteDBInstance",
      "wafv2:DeleteWebACL",
    ]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/lab-switch"
      values   = [var.zone]
    }
  }

  dynamic "statement" {
    for_each = var.session_user == null ? [] : [var.session_user]

    content {
      sid       = "DeleteThePipelinesKeys"
      actions   = ["iam:DeleteAccessKey", "iam:ListAccessKeys"]
      resources = ["${local.iam}:user/${statement.value}"]
    }
  }

  dynamic "statement" {
    for_each = var.deletes_secrets ? [1] : []

    content {
      sid       = "SeeTheSessionsSecrets"
      actions   = ["secretsmanager:ListSecrets"]
      resources = ["*"]
    }
  }

  dynamic "statement" {
    for_each = var.deletes_secrets ? [1] : []

    content {
      sid       = "DeleteTheSessionsSecrets"
      actions   = ["secretsmanager:DeleteSecret"]
      resources = ["*"]

      condition {
        test     = "StringEquals"
        variable = "aws:ResourceTag/lab-switch"
        values   = [var.zone]
      }
    }
  }
}

resource "aws_iam_role_policy" "off" {
  name   = "switch-off"
  role   = aws_iam_role.this["off"].id
  policy = data.aws_iam_policy_document.off.json
}
