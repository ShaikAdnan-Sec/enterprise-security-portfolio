locals {
  services = toset(["identity", "wallet-api", "kyc", "notifications", "ledger", "promotions", "merchant-api", "merchant-dashboard", "back-office"])
}

resource "aws_ecr_repository" "service" {
  for_each = local.services

  name                 = "orvessapay/${each.key}"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "service" {
  for_each = local.services

  repository = aws_ecr_repository.service[each.key].name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Images are built again for every session"
      selection    = { tagStatus = "any", countType = "sinceImagePushed", countUnit = "days", countNumber = 1 }
      action       = { type = "expire" }
    }]
  })
}

resource "aws_iam_user" "pipeline" {
  name = "orvessapay-ci"
}

data "aws_iam_policy_document" "pipeline" {
  statement {
    sid       = "SignInToTheRegistry"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid = "PushTheServicesImages"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:CompleteLayerUpload",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart",
    ]
    resources = [for repository in aws_ecr_repository.service : repository.arn]
  }

  statement {
    sid       = "FindTheCluster"
    actions   = ["eks:DescribeCluster"]
    resources = ["${local.arn}:eks:${var.region}:${var.staging_account_id}:cluster/${local.name}"]
  }

  statement {
    sid       = "FindTheGatewayInstance"
    actions   = ["ec2:DescribeInstances"]
    resources = ["*"]
  }

  statement {
    sid       = "OpenATunnelThroughTheGatewayInstance"
    actions   = ["ssm:StartSession"]
    resources = ["${local.arn}:ec2:${var.region}:${var.staging_account_id}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "ssm:resourceTag/Name"
      values   = ["${local.name}-egress"]
    }

    condition {
      test     = "BoolIfExists"
      variable = "ssm:SessionDocumentAccessCheck"
      values   = ["true"]
    }
  }

  statement {
    sid       = "OnlyForwardPorts"
    actions   = ["ssm:StartSession"]
    resources = ["${local.arn}:ssm:${var.region}::document/AWS-StartPortForwardingSessionToRemoteHost"]
  }

  statement {
    sid       = "UseAndEndItsOwnSessions"
    actions   = ["ssm:TerminateSession", "ssmmessages:OpenDataChannel"]
    resources = ["${local.arn}:ssm:${var.region}:${var.staging_account_id}:session/${aws_iam_user.pipeline.name}-*"]
  }
}

resource "aws_iam_policy" "pipeline" {
  name        = "orvessapay-ci-deploy"
  description = "What the delivery pipeline may do in staging"
  policy      = data.aws_iam_policy_document.pipeline.json
}

resource "aws_iam_user_policy_attachment" "pipeline" {
  user       = aws_iam_user.pipeline.name
  policy_arn = aws_iam_policy.pipeline.arn
}

data "aws_iam_policy_document" "outside_the_scenario" {
  statement {
    sid       = "NothingAtAll"
    effect    = "Deny"
    actions   = ["*"]
    resources = ["*"]
  }
}

resource "aws_iam_policy" "outside_the_scenario" {
  name        = "orvessapay-outside-the-scenario"
  description = "Boundary of the user whose key is in the repository's history. It allows nothing"
  policy      = data.aws_iam_policy_document.outside_the_scenario.json
}

resource "aws_iam_user" "developer" {
  name                 = "orvessapay-wallet-dev"
  permissions_boundary = aws_iam_policy.outside_the_scenario.arn
}

data "aws_iam_policy_document" "developer" {
  statement {
    sid       = "ReadStagingDocuments"
    actions   = ["s3:GetObject"]
    resources = ["${module.platform.document_store}/*"]
  }

  statement {
    sid       = "ListStagingDocuments"
    actions   = ["s3:ListBucket"]
    resources = [module.platform.document_store]
  }
}

resource "aws_iam_user_policy" "developer" {
  name   = "staging-documents"
  user   = aws_iam_user.developer.name
  policy = data.aws_iam_policy_document.developer.json
}

resource "aws_iam_access_key" "developer" {
  user = aws_iam_user.developer.name
}

resource "random_password" "committed" {
  length  = 24
  special = false
}
