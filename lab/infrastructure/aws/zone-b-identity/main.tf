data "aws_organizations_organization" "current" {}

data "aws_iam_role" "github" {
  for_each = {
    build = "lab-github-zone-b"
    off   = "lab-github-zone-b-off"
  }

  name = each.value
}

locals {
  accounts = { for account in data.aws_organizations_organization.current.accounts : account.name => account.id if contains(["orvessa-zone-b-sendera", "orvessa-zone-a-datacentre"], account.name) }
  zone_a   = local.accounts["orvessa-zone-a-datacentre"]
  zone_b   = local.accounts["orvessa-zone-b-sendera"]
}

module "zone_b" {
  source = "../modules/zone-roles"

  providers = {
    aws = aws.zone_b
  }

  zone              = "zone-b"
  resource_prefix   = "orvessa-zone-b"
  deletes_secrets   = true
  trusted_role_arns = { for key, role in data.aws_iam_role.github : key => role.arn }
}

data "aws_iam_policy_document" "link_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [data.aws_iam_role.github["build"].arn]
    }
  }
}

resource "aws_iam_role" "link" {
  provider = aws.zone_a

  name                 = "lab-zone-a-sendera-link"
  description          = "Lets Zone B's build accept its peering, route Kuching head office, and make corp's side of the forest trust on DC01, and nothing else"
  assume_role_policy   = data.aws_iam_policy_document.link_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "link" {
  statement {
    sid       = "SeeZoneA"
    actions   = ["ec2:Describe*", "ssm:DescribeInstanceInformation", "ssm:DescribeSessions", "ssm:GetConnectionStatus", "ssm:GetCommandInvocation", "ssm:ListCommandInvocations", "ssm:ListCommands", "s3:ListAllMyBuckets"]
    resources = ["*"]
  }

  statement {
    sid       = "AcceptOnlyZoneBsPeering"
    actions   = ["ec2:AcceptVpcPeeringConnection", "ec2:CreateTags", "ec2:DeleteTags"]
    resources = ["arn:aws:ec2:${var.region}:${local.zone_a}:vpc-peering-connection/*"]

    condition {
      test     = "ArnLike"
      variable = "ec2:RequesterVpc"
      values   = ["arn:aws:ec2:${var.region}:${local.zone_b}:vpc/*"]
    }
  }

  statement {
    sid       = "AcceptIntoZoneAsNetwork"
    actions   = ["ec2:AcceptVpcPeeringConnection"]
    resources = ["arn:aws:ec2:${var.region}:${local.zone_a}:vpc/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Name"
      values   = ["orvessa-zone-a"]
    }
  }

  statement {
    sid       = "RouteTheSitesToSendera"
    actions   = ["ec2:CreateRoute", "ec2:ReplaceRoute", "ec2:DeleteRoute"]
    resources = ["arn:aws:ec2:${var.region}:${local.zone_a}:route-table/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Name"
      values   = ["orvessa-zone-a-sites"]
    }
  }

  statement {
    sid       = "ReadTheCorpForestPassword"
    actions   = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
    resources = ["arn:aws:secretsmanager:${var.region}:${local.zone_a}:secret:orvessa-zone-a/forest-administrator-*"]
  }

  statement {
    sid       = "ReachDC01Only"
    actions   = ["ssm:StartSession", "ssm:SendCommand"]
    resources = ["arn:aws:ec2:${var.region}:${local.zone_a}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "ssm:resourceTag/Name"
      values   = ["DC01"]
    }
  }

  statement {
    sid       = "ThroughTheShellAndPowerShellDocumentsOnly"
    actions   = ["ssm:StartSession", "ssm:SendCommand"]
    resources = ["arn:aws:ssm:${var.region}:${local.zone_a}:document/SSM-SessionManagerRunShell", "arn:aws:ssm:${var.region}::document/AWS-RunPowerShellScript"]
  }

  statement {
    sid       = "EndItsSessions"
    actions   = ["ssm:TerminateSession", "ssm:ResumeSession"]
    resources = ["arn:aws:ssm:${var.region}:${local.zone_a}:session/*"]
  }

  statement {
    sid       = "PassFilesThroughZoneAsTransferBucket"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["arn:aws:s3:::orvessa-zone-a-transfer-*/*"]
  }

  statement {
    sid       = "ListZoneAsTransferBucket"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = ["arn:aws:s3:::orvessa-zone-a-transfer-*"]
  }
}

resource "aws_iam_role_policy" "link" {
  provider = aws.zone_a

  name   = "sendera-link"
  role   = aws_iam_role.link.id
  policy = data.aws_iam_policy_document.link.json
}
