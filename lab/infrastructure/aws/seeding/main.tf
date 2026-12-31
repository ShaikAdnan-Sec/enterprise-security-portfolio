data "aws_iam_role" "apply" {
  name = "lab-github-terraform-apply"
}

data "aws_iam_role" "zone_d" {
  name = "lab-github-zone-d"
}

data "aws_iam_role" "zone_c" {
  name = "lab-github-zone-c"
}

data "aws_iam_role" "zone_a" {
  name = "lab-github-zone-a"
}

data "aws_iam_role" "zone_b" {
  name = "lab-github-zone-b"
}

data "aws_iam_policy_document" "reader_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [data.aws_iam_role.apply.arn, data.aws_iam_role.zone_d.arn, data.aws_iam_role.zone_c.arn, data.aws_iam_role.zone_a.arn, data.aws_iam_role.zone_b.arn]
    }
  }
}

resource "aws_iam_role" "reader" {
  name                 = "lab-seed-reader"
  description          = "Reads the blind seeding seed for zone builds and the final reveal"
  assume_role_policy   = data.aws_iam_policy_document.reader_trust.json
  max_session_duration = 3600
}

resource "aws_secretsmanager_secret" "seed" {
  name                    = "orvessa-lab/variant-seed"
  description             = "Sealed seed of each blind seeding draw. Read only through lab-seed-reader."
  recovery_window_in_days = 30
}

data "aws_iam_policy_document" "reader" {
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.seed.arn]
  }
}

resource "aws_iam_role_policy" "reader" {
  name   = "read-seed"
  role   = aws_iam_role.reader.id
  policy = data.aws_iam_policy_document.reader.json
}

data "aws_iam_policy_document" "seed" {
  statement {
    sid       = "OnlyTheReaderRoleReads"
    effect    = "Deny"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "ArnNotEquals"
      variable = "aws:PrincipalArn"
      values   = [aws_iam_role.reader.arn]
    }
  }

  statement {
    sid    = "OnlyTheApplyRoleWrites"
    effect = "Deny"
    actions = [
      "secretsmanager:DeleteSecret",
      "secretsmanager:PutSecretValue",
      "secretsmanager:UpdateSecret",
      "secretsmanager:UpdateSecretVersionStage",
    ]
    resources = ["*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "ArnNotEquals"
      variable = "aws:PrincipalArn"
      values   = [data.aws_iam_role.apply.arn]
    }
  }
}

resource "aws_secretsmanager_secret_policy" "seed" {
  secret_arn          = aws_secretsmanager_secret.seed.arn
  policy              = data.aws_iam_policy_document.seed.json
  block_public_policy = true
}
