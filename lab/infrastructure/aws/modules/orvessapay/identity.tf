data "aws_iam_policy_document" "pod_trust" {
  statement {
    actions = ["sts:AssumeRole", "sts:TagSession"]

    principals {
      type        = "Service"
      identifiers = ["pods.eks.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.account_id]
    }
  }
}

locals {
  pods = {
    kyc               = data.aws_iam_policy_document.kyc_service.json
    loader            = data.aws_iam_policy_document.loader.json
    notifications     = data.aws_iam_policy_document.notifications.json
    support-assistant = data.aws_iam_policy_document.support_assistant.json
  }
}

resource "aws_iam_role" "pod" {
  for_each = local.pods

  name               = "orvessapay-${each.key}"
  description        = "What the ${each.key} pod may do in AWS"
  assume_role_policy = data.aws_iam_policy_document.pod_trust.json
}

resource "aws_iam_role_policy" "pod" {
  for_each = local.pods

  name   = each.key
  role   = aws_iam_role.pod[each.key].id
  policy = each.value
}

data "aws_iam_policy_document" "kyc_service" {
  statement {
    sid       = "KeepDocuments"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.kyc["documents"].arn}/kyc/*"]
  }

  statement {
    sid       = "WriteExports"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.kyc["exports"].arn}/exports/*"]
  }
}

data "aws_iam_policy_document" "loader" {
  statement {
    sid       = "FindTheBuckets"
    actions   = ["s3:ListBucket"]
    resources = [for bucket in aws_s3_bucket.kyc : bucket.arn]
  }

  statement {
    sid       = "LoadDocuments"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.kyc["documents"].arn}/kyc/*"]
  }
}

data "aws_iam_policy_document" "notifications" {
  statement {
    sid       = "DeployTheMessageHandler"
    actions   = ["lambda:CreateFunction", "lambda:GetFunction", "lambda:InvokeFunction", "lambda:UpdateFunctionCode"]
    resources = ["${local.arn}:lambda:${var.region}:${var.account_id}:function:*"]
  }

  statement {
    sid       = "PassTheHandlersRole"
    actions   = ["iam:PassRole"]
    resources = ["${local.arn}:iam::${var.account_id}:role/orvessapay-*"]
  }
}

data "aws_iam_policy_document" "support_assistant" {
  statement {
    sid       = "AskTheModelInSingapore"
    actions   = ["bedrock:InvokeModel"]
    resources = ["${local.arn}:bedrock:ap-southeast-1::foundation-model/anthropic.claude-sonnet-5"]
  }
}

data "aws_iam_policy_document" "service_trust" {
  for_each = {
    cluster             = "eks.amazonaws.com"
    nodes               = "ec2.amazonaws.com"
    egress              = "ec2.amazonaws.com"
    platform-automation = "lambda.amazonaws.com"
  }

  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = [each.value]
    }
  }
}

resource "aws_iam_role" "platform" {
  for_each = data.aws_iam_policy_document.service_trust

  name               = "orvessapay-${each.key}"
  assume_role_policy = each.value.json
}

resource "aws_iam_role_policy_attachment" "platform" {
  for_each = {
    AdministratorAccess                = "platform-automation"
    AmazonEKSClusterPolicy             = "cluster"
    AmazonEKSWorkerNodePolicy          = "nodes"
    AmazonEKS_CNI_Policy               = "nodes"
    AmazonEC2ContainerRegistryPullOnly = "nodes"
    AmazonSSMManagedInstanceCore       = "egress"
  }

  role       = aws_iam_role.platform[each.value].name
  policy_arn = "${local.arn}:iam::aws:policy/${each.key}"
}

resource "aws_iam_instance_profile" "egress" {
  name = "orvessapay-egress"
  role = aws_iam_role.platform["egress"].name
}
