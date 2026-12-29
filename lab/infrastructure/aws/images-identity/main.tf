data "aws_organizations_organization" "current" {}

data "aws_iam_role" "github" {
  name = "lab-github-images"
}

locals {
  account_id = one([for account in data.aws_organizations_organization.current.accounts : account.id if account.name == "orvessa-shared-services"])
  ec2        = "arn:aws:ec2:${var.region}:${local.account_id}"
  image      = "arn:aws:ec2:${var.region}::image"
  snapshot   = "arn:aws:ec2:${var.region}::snapshot"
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
    resources = ["${local.image}/*"]
  }

  statement {
    sid       = "StartOnlyTheApprovedSizesTaggedAsBuilds"
    actions   = ["ec2:RunInstances"]
    resources = ["${local.ec2}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "ec2:InstanceType"
      values   = var.instance_types
    }

    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/lab-managed"
      values   = ["packer"]
    }
  }

  statement {
    sid       = "StartFromVendorImagesOnly"
    actions   = ["ec2:RunInstances"]
    resources = ["${local.image}/*"]

    condition {
      test     = "StringEquals"
      variable = "ec2:Owner"
      values   = ["amazon", "801119661308", "309956199498", "099720109477"]
    }
  }

  statement {
    sid       = "UseTheDefaultNetworkAndNewDisks"
    actions   = ["ec2:RunInstances"]
    resources = ["${local.ec2}:subnet/*", "${local.ec2}:network-interface/*", "${local.ec2}:volume/*"]
  }

  statement {
    sid       = "UseOnlyTheBuildsKeyAndFirewall"
    actions   = ["ec2:RunInstances"]
    resources = ["${local.ec2}:security-group/*", "${local.ec2}:key-pair/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/lab-managed"
      values   = ["packer"]
    }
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
    sid       = "MakeATaggedKeyAndFirewall"
    actions   = ["ec2:CreateKeyPair", "ec2:CreateSecurityGroup"]
    resources = ["${local.ec2}:key-pair/*", "${local.ec2}:security-group/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/lab-managed"
      values   = ["packer"]
    }
  }

  statement {
    sid       = "PlaceTheFirewallInTheVpc"
    actions   = ["ec2:CreateSecurityGroup"]
    resources = ["${local.ec2}:vpc/*"]
  }

  statement {
    sid       = "RemoveOnlyTheBuildsKeyAndFirewall"
    actions   = ["ec2:DeleteKeyPair", "ec2:DeleteSecurityGroup"]
    resources = ["${local.ec2}:key-pair/*", "${local.ec2}:security-group/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/lab-managed"
      values   = ["packer"]
    }
  }

  statement {
    sid       = "TagOnlyWhatABuildCreates"
    actions   = ["ec2:CreateTags"]
    resources = ["${local.ec2}:instance/*", "${local.ec2}:network-interface/*", "${local.ec2}:volume/*", "${local.ec2}:security-group/*", "${local.ec2}:key-pair/*", "${local.image}/*", "${local.snapshot}/*"]

    condition {
      test     = "StringEquals"
      variable = "ec2:CreateAction"
      values   = ["RunInstances", "CreateSecurityGroup", "CreateKeyPair", "CreateImage"]
    }
  }

  statement {
    sid       = "TagOnlyBuiltImages"
    actions   = ["ec2:CreateTags"]
    resources = ["${local.image}/*", "${local.snapshot}/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/lab-managed"
      values   = ["packer"]
    }
  }

  statement {
    sid       = "CaptureOnlyBuildInstances"
    actions   = ["ec2:CreateImage"]
    resources = ["${local.ec2}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/lab-managed"
      values   = ["packer"]
    }
  }

  statement {
    sid       = "CaptureIntoTaggedImages"
    actions   = ["ec2:CreateImage"]
    resources = ["${local.image}/*", "${local.snapshot}/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/lab-managed"
      values   = ["packer"]
    }
  }

  statement {
    sid       = "ShareOrRemoveOnlyBuiltImages"
    actions   = ["ec2:ModifyImageAttribute", "ec2:DeregisterImage", "ec2:DeleteSnapshot"]
    resources = ["${local.image}/*", "${local.snapshot}/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/lab-managed"
      values   = ["packer"]
    }
  }

  statement {
    sid       = "ReachOnlyBuildInstances"
    actions   = ["ssm:StartSession"]
    resources = ["${local.ec2}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "ssm:resourceTag/lab-managed"
      values   = ["packer"]
    }
  }

  statement {
    sid       = "ForwardAPortOnly"
    actions   = ["ssm:StartSession"]
    resources = ["arn:aws:ssm:${var.region}::document/AWS-StartPortForwardingSession"]
  }

  statement {
    sid       = "UseAndEndItsOwnSessions"
    actions   = ["ssm:TerminateSession", "ssm:ResumeSession", "ssmmessages:OpenDataChannel"]
    resources = ["arn:aws:ssm:${var.region}:${local.account_id}:session/*"]

    condition {
      test     = "StringEquals"
      variable = "ssm:resourceTag/aws:ssmmessages:session-id"
      values   = ["$${aws:userid}"]
    }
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

resource "aws_ec2_image_block_public_access" "shared" {
  provider = aws.shared

  state = "block-new-sharing"
}
