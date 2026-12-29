data "aws_organizations_organization" "current" {}

data "aws_iam_role" "github" {
  name = "lab-github-images"
}

locals {
  account_id = one([for account in data.aws_organizations_organization.current.accounts : account.id if account.name == "orvessa-shared-services"])
  ec2        = "arn:aws:ec2:${var.region}:${local.account_id}"
  launched = [
    "${local.ec2}:instance/*",
    "${local.ec2}:volume/*",
    "${local.ec2}:network-interface/*",
    "${local.ec2}:security-group/*",
    "${local.ec2}:subnet/*",
    "${local.ec2}:key-pair/*",
    "arn:aws:ec2:${var.region}::image/*",
    "${local.ec2}:image/*",
  ]
}

data "aws_iam_policy_document" "build_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [data.aws_iam_role.github.arn]
    }
  }
}

resource "aws_iam_role" "build" {
  provider = aws.shared

  name                 = "lab-images-build"
  description          = "Builds the lab's machine images with Packer and can do nothing else"
  assume_role_policy   = data.aws_iam_policy_document.build_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "build" {
  statement {
    sid = "SeeWhatTheBuildUses"
    actions = [
      "ec2:DescribeImages",
      "ec2:DescribeInstances",
      "ec2:DescribeInstanceStatus",
      "ec2:DescribeKeyPairs",
      "ec2:DescribeRegions",
      "ec2:DescribeSecurityGroups",
      "ec2:DescribeSnapshots",
      "ec2:DescribeSubnets",
      "ec2:DescribeTags",
      "ec2:DescribeVolumes",
      "ec2:DescribeVpcs",
      "ssm:DescribeInstanceInformation",
      "ssm:DescribeSessions",
      "organizations:DescribeOrganization",
    ]
    resources = ["*"]
  }

  statement {
    sid       = "ReadTheImagesItBuilds"
    actions   = ["ec2:DescribeImageAttribute"]
    resources = ["${local.ec2}:image/*", "arn:aws:ec2:${var.region}::image/*"]
  }

  statement {
    sid       = "StartOnlyTheApprovedSizes"
    actions   = ["ec2:RunInstances"]
    resources = ["${local.ec2}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "ec2:InstanceType"
      values   = var.instance_types
    }
  }

  statement {
    sid       = "UseWhatAnInstanceIsStartedWith"
    actions   = ["ec2:RunInstances"]
    resources = [for arn in local.launched : arn if !endswith(arn, ":instance/*")]
  }

  statement {
    sid       = "StopAndRemoveOnlyBuildInstances"
    actions   = ["ec2:StopInstances", "ec2:TerminateInstances"]
    resources = ["${local.ec2}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/lab-managed"
      values   = ["packer"]
    }
  }

  statement {
    sid = "KeepTheTemporaryKeyAndFirewall"
    actions = [
      "ec2:CreateKeyPair",
      "ec2:DeleteKeyPair",
      "ec2:CreateSecurityGroup",
      "ec2:AuthorizeSecurityGroupIngress",
      "ec2:DeleteSecurityGroup",
    ]
    resources = ["${local.ec2}:key-pair/*", "${local.ec2}:security-group/*", "${local.ec2}:vpc/*"]
  }

  statement {
    sid       = "CaptureTagAndShareTheImage"
    actions   = ["ec2:CreateImage", "ec2:CreateTags", "ec2:ModifyImageAttribute"]
    resources = ["${local.ec2}:instance/*", "${local.ec2}:image/*", "${local.ec2}:snapshot/*", "${local.ec2}:volume/*", "${local.ec2}:security-group/*", "${local.ec2}:key-pair/*", "arn:aws:ec2:${var.region}::image/*", "arn:aws:ec2:${var.region}::snapshot/*"]
  }

  statement {
    sid       = "ReachTheBuildInstance"
    actions   = ["ssm:StartSession"]
    resources = ["${local.ec2}:instance/*", "arn:aws:ssm:${var.region}::document/AWS-StartPortForwardingSession"]
  }

  statement {
    sid       = "EndItsOwnSessions"
    actions   = ["ssm:TerminateSession", "ssm:ResumeSession"]
    resources = ["arn:aws:ssm:${var.region}:${local.account_id}:session/*"]
  }

  statement {
    sid       = "GiveTheBuildInstanceItsProfile"
    actions   = ["iam:GetInstanceProfile"]
    resources = [aws_iam_instance_profile.build.arn]
  }

  statement {
    sid       = "PassOnlyTheBuildInstanceRole"
    actions   = ["iam:PassRole"]
    resources = [aws_iam_role.instance.arn]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "build" {
  provider = aws.shared

  name   = "build-images"
  role   = aws_iam_role.build.id
  policy = data.aws_iam_policy_document.build.json
}

data "aws_iam_policy_document" "instance_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "instance" {
  provider = aws.shared

  name                 = "orvessa-image-build"
  description          = "Lets a build instance talk to Session Manager and nothing else"
  assume_role_policy   = data.aws_iam_policy_document.instance_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "instance" {
  statement {
    sid       = "RegisterWithSessionManager"
    actions   = ["ssm:UpdateInstanceInformation"]
    resources = ["${local.ec2}:instance/*"]
  }

  statement {
    sid = "CarryTheSessions"
    actions = [
      "ssmmessages:CreateControlChannel",
      "ssmmessages:CreateDataChannel",
      "ssmmessages:OpenControlChannel",
      "ssmmessages:OpenDataChannel",
      "ec2messages:AcknowledgeMessage",
      "ec2messages:DeleteMessage",
      "ec2messages:FailMessage",
      "ec2messages:GetEndpoint",
      "ec2messages:GetMessages",
      "ec2messages:SendReply",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "instance" {
  provider = aws.shared

  name   = "session-manager"
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.instance.json
}

resource "aws_iam_instance_profile" "build" {
  provider = aws.shared

  name = "orvessa-image-build"
  role = aws_iam_role.instance.name
}
