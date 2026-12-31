data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

locals {
  zone_d_state  = "azure/zone-d.tfstate"
  zone_c_states = ["aws/zone-c.tfstate", "aws/zone-c-staging.tfstate", "aws/zone-c-sandbox.tfstate"]
  sealed_states = concat([local.zone_d_state, "azure/europe-identity.tfstate"], local.zone_c_states)

  account_id   = data.aws_caller_identity.current.account_id
  state_bucket = "orvessa-lab-tfstate-${local.account_id}"
  github_sub   = "repo:${split("/", var.github_repository)[0]}@${var.github_owner_id}/${split("/", var.github_repository)[1]}@${var.github_repository_id}"
}

data "aws_iam_policy_document" "state_key" {
  statement {
    sid       = "AccountAdministration"
    actions   = ["kms:*"]
    resources = ["*"]

    principals {
      type        = "AWS"
      identifiers = ["arn:${data.aws_partition.current.partition}:iam::${local.account_id}:root"]
    }
  }

  statement {
    sid       = "TerraformRolesUseKey"
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey", "kms:DescribeKey"]
    resources = ["*"]

    principals {
      type        = "AWS"
      identifiers = [aws_iam_role.plan.arn, aws_iam_role.apply.arn, aws_iam_role.zone_d.arn, aws_iam_role.zone_c["build"].arn, aws_iam_role.zone_a["build"].arn, aws_iam_role.zone_b["build"].arn]
    }
  }
}

resource "aws_kms_key" "state" {
  description             = "Encrypts Terraform state for the Orvessa lab"
  enable_key_rotation     = true
  deletion_window_in_days = 30
  policy                  = data.aws_iam_policy_document.state_key.json
}

resource "aws_kms_alias" "state" {
  name          = "alias/orvessa-lab-tfstate"
  target_key_id = aws_kms_key.state.key_id
}

resource "aws_s3_bucket" "state" {
  bucket = local.state_bucket
}

resource "aws_s3_bucket_ownership_controls" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    bucket_key_enabled = true

    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.state.arn
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    id     = "expire-old-state-versions"
    status = "Enabled"

    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 90
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

data "aws_iam_policy_document" "state_bucket" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.state.arn, "${aws_s3_bucket.state.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "state" {
  bucket = aws_s3_bucket.state.id
  policy = data.aws_iam_policy_document.state_bucket.json

  depends_on = [aws_s3_bucket_public_access_block.state]
}

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "plan_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_sub}:pull_request", "${local.github_sub}:ref:refs/heads/main"]
    }
  }
}

data "aws_iam_policy_document" "apply_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_sub}:environment:${var.apply_environment}"]
    }
  }
}

resource "aws_iam_role" "plan" {
  name                 = "lab-github-terraform-plan"
  description          = "Read-only Terraform plans from pull requests and main"
  assume_role_policy   = data.aws_iam_policy_document.plan_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role" "apply" {
  name                 = "lab-github-terraform-apply"
  description          = "Terraform apply from the protected GitHub environment only"
  assume_role_policy   = data.aws_iam_policy_document.apply_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "plan_read_only" {
  role       = aws_iam_role.plan.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/ReadOnlyAccess"
}

resource "aws_iam_role_policy_attachment" "apply_admin" {
  role       = aws_iam_role.apply.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/AdministratorAccess"
}

data "aws_iam_policy_document" "plan_state" {
  statement {
    sid       = "ListStateBucket"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]
  }

  statement {
    sid       = "ReadStateAndManageLocks"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.state.arn}/*"]
  }

  statement {
    sid       = "UseStateKey"
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.state.arn]
  }

  statement {
    sid       = "NeverReadSealedState"
    effect    = "Deny"
    actions   = ["s3:GetObject", "s3:GetObjectVersion", "s3:PutObject", "s3:DeleteObject"]
    resources = [for name in local.sealed_states : "${aws_s3_bucket.state.arn}/${name}*"]
  }
}

resource "aws_iam_role_policy" "plan_state" {
  name   = "terraform-state-access"
  role   = aws_iam_role.plan.id
  policy = data.aws_iam_policy_document.plan_state.json
}

resource "aws_budgets_budget" "organization" {
  name         = "orvessa-lab-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = [50, 80, 100]

    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.alert_email]
    }
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alert_email]
  }
}

data "aws_iam_policy_document" "zone_d_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_sub}:environment:${var.zone_d_environment}"]
    }
  }
}

resource "aws_iam_role" "zone_d" {
  name                 = "lab-github-zone-d"
  description          = "Holds the Zone D state and reads the sealed draw for Azure builds"
  assume_role_policy   = data.aws_iam_policy_document.zone_d_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "zone_d" {
  statement {
    sid       = "ListZoneDState"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${local.zone_d_state}*"]
    }
  }

  statement {
    sid       = "KeepZoneDState"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.state.arn}/${local.zone_d_state}"]
  }

  statement {
    sid       = "LockZoneDState"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.state.arn}/${local.zone_d_state}.tflock"]
  }

  statement {
    sid       = "UseStateKey"
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.state.arn]
  }

  statement {
    sid       = "ReadTheSealedDraw"
    actions   = ["sts:AssumeRole"]
    resources = ["arn:${data.aws_partition.current.partition}:iam::${local.account_id}:role/lab-seed-reader"]
  }
}

resource "aws_iam_role_policy" "zone_d" {
  name   = "zone-d-builds"
  role   = aws_iam_role.zone_d.id
  policy = data.aws_iam_policy_document.zone_d.json
}

data "aws_organizations_organization" "current" {}

locals {
  zone_c_roles = {
    build = {
      name        = "lab-github-zone-c"
      environment = var.zone_c_environment
      description = "Holds the Zone C state, reads the sealed draw and builds Zone C in its accounts"
      zones       = ["zone-c", "zone-c-staging", "zone-c-sandbox"]
    }
    off = {
      name        = "lab-github-zone-c-off"
      environment = var.zone_c_off_environment
      description = "Switches Zone C off without a reviewer and can do nothing else"
      zones       = ["zone-c", "zone-c-staging", "zone-c-sandbox"]
    }
    assistant = {
      name        = "lab-github-zone-c-assistant"
      environment = var.assistant_environment
      description = "Asks the support assistant's model in staging for its live tests and can do nothing else"
      zones       = ["zone-c-staging"]
    }
  }
}

data "aws_iam_policy_document" "zone_c_trust" {
  for_each = local.zone_c_roles

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_sub}:environment:${each.value.environment}"]
    }
  }
}

resource "aws_iam_role" "zone_c" {
  for_each = local.zone_c_roles

  name                 = each.value.name
  description          = each.value.description
  assume_role_policy   = data.aws_iam_policy_document.zone_c_trust[each.key].json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "zone_c_accounts" {
  for_each = local.zone_c_roles

  statement {
    sid       = "ActInTheZoneAccounts"
    actions   = ["sts:AssumeRole"]
    resources = concat([for zone in each.value.zones : "arn:${data.aws_partition.current.partition}:iam::*:role/lab-${zone}-${each.key}"], contains(["build", "off"], each.key) ? ["arn:${data.aws_partition.current.partition}:iam::*:role/lab-monitoring-${each.key}"] : [])

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceOrgID"
      values   = [data.aws_organizations_organization.current.id]
    }
  }
}

resource "aws_iam_role_policy" "zone_c_accounts" {
  for_each = local.zone_c_roles

  name   = "zone-c-accounts"
  role   = aws_iam_role.zone_c[each.key].id
  policy = data.aws_iam_policy_document.zone_c_accounts[each.key].json
}

data "aws_iam_policy_document" "zone_c_state" {
  statement {
    sid       = "ListZoneCState"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = [for name in concat(local.zone_c_states, [local.monitoring_state]) : "${name}*"]
    }
  }

  statement {
    sid       = "KeepZoneCState"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = [for name in concat(local.zone_c_states, [local.monitoring_state]) : "${aws_s3_bucket.state.arn}/${name}"]
  }

  statement {
    sid       = "LockZoneCState"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = [for name in concat(local.zone_c_states, [local.monitoring_state]) : "${aws_s3_bucket.state.arn}/${name}.tflock"]
  }

  statement {
    sid       = "UseStateKey"
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey", "kms:DescribeKey"]
    resources = [aws_kms_key.state.arn]
  }

  statement {
    sid       = "ReadTheSealedDraw"
    actions   = ["sts:AssumeRole"]
    resources = ["arn:${data.aws_partition.current.partition}:iam::${local.account_id}:role/lab-seed-reader"]
  }
}

resource "aws_iam_role_policy" "zone_c_state" {
  name   = "zone-c-builds"
  role   = aws_iam_role.zone_c["build"].id
  policy = data.aws_iam_policy_document.zone_c_state.json
}

data "aws_iam_policy_document" "images_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_sub}:environment:${var.images_environment}"]
    }
  }
}

resource "aws_iam_role" "images" {
  name                 = "lab-github-images"
  description          = "Builds the machine images in the shared-services account and can do nothing else"
  assume_role_policy   = data.aws_iam_policy_document.images_trust.json
  max_session_duration = 7200
}

data "aws_iam_policy_document" "images_account" {
  statement {
    sid       = "BuildInTheSharedServicesAccount"
    actions   = ["sts:AssumeRole"]
    resources = ["arn:${data.aws_partition.current.partition}:iam::*:role/lab-images-build"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceOrgID"
      values   = [data.aws_organizations_organization.current.id]
    }
  }
}

resource "aws_iam_role_policy" "images_account" {
  name   = "images-account"
  role   = aws_iam_role.images.id
  policy = data.aws_iam_policy_document.images_account.json
}

locals {
  zone_a_state     = "aws/zone-a.tfstate"
  monitoring_state = "aws/monitoring.tfstate"
  zone_a_roles = {
    build = {
      name        = "lab-github-zone-a"
      environment = var.zone_a_environment
      description = "Holds the Zone A state, reads the sealed draw and builds Zone A in its account"
    }
    off = {
      name        = "lab-github-zone-a-off"
      environment = var.zone_c_off_environment
      description = "Switches Zone A off without a reviewer and can do nothing else"
    }
  }
}

data "aws_iam_policy_document" "zone_a_trust" {
  for_each = local.zone_a_roles

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_sub}:environment:${each.value.environment}"]
    }
  }
}

resource "aws_iam_role" "zone_a" {
  for_each = local.zone_a_roles

  name                 = each.value.name
  description          = each.value.description
  assume_role_policy   = data.aws_iam_policy_document.zone_a_trust[each.key].json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "zone_a_account" {
  for_each = local.zone_a_roles

  statement {
    sid       = "ActInTheZoneAccount"
    actions   = ["sts:AssumeRole"]
    resources = ["arn:${data.aws_partition.current.partition}:iam::*:role/lab-zone-a-${each.key}", "arn:${data.aws_partition.current.partition}:iam::*:role/lab-monitoring-${each.key}"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceOrgID"
      values   = [data.aws_organizations_organization.current.id]
    }
  }
}

resource "aws_iam_role_policy" "zone_a_account" {
  for_each = local.zone_a_roles

  name   = "zone-a-account"
  role   = aws_iam_role.zone_a[each.key].id
  policy = data.aws_iam_policy_document.zone_a_account[each.key].json
}

data "aws_iam_policy_document" "zone_a_state" {
  statement {
    sid       = "ListZoneAState"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${local.zone_a_state}*", "${local.monitoring_state}*"]
    }
  }

  statement {
    sid       = "KeepZoneAState"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.state.arn}/${local.zone_a_state}", "${aws_s3_bucket.state.arn}/${local.monitoring_state}"]
  }

  statement {
    sid       = "LockZoneAState"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.state.arn}/${local.zone_a_state}.tflock", "${aws_s3_bucket.state.arn}/${local.monitoring_state}.tflock"]
  }

  statement {
    sid       = "UseStateKey"
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey", "kms:DescribeKey"]
    resources = [aws_kms_key.state.arn]
  }

  statement {
    sid       = "ReadTheSealedDraw"
    actions   = ["sts:AssumeRole"]
    resources = ["arn:${data.aws_partition.current.partition}:iam::${local.account_id}:role/lab-seed-reader"]
  }
}

resource "aws_iam_role_policy" "zone_a_state" {
  name   = "zone-a-builds"
  role   = aws_iam_role.zone_a["build"].id
  policy = data.aws_iam_policy_document.zone_a_state.json
}

locals {
  zone_b_state = "aws/zone-b.tfstate"
  zone_b_roles = {
    build = {
      name        = "lab-github-zone-b"
      environment = var.zone_b_environment
      description = "Holds the Zone B state, reads the sealed draw, builds Zone B in its account and takes the link into Zone A's"
      assumes     = ["lab-zone-b-build", "lab-zone-a-sendera-link"]
    }
    off = {
      name        = "lab-github-zone-b-off"
      environment = var.zone_c_off_environment
      description = "Switches Zone B off without a reviewer and can do nothing else"
      assumes     = ["lab-zone-b-off"]
    }
  }
}

data "aws_iam_policy_document" "zone_b_trust" {
  for_each = local.zone_b_roles

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_sub}:environment:${each.value.environment}"]
    }
  }
}

resource "aws_iam_role" "zone_b" {
  for_each = local.zone_b_roles

  name                 = each.value.name
  description          = each.value.description
  assume_role_policy   = data.aws_iam_policy_document.zone_b_trust[each.key].json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "zone_b_account" {
  for_each = local.zone_b_roles

  statement {
    sid       = "ActInTheZoneAccounts"
    actions   = ["sts:AssumeRole"]
    resources = [for role in each.value.assumes : "arn:${data.aws_partition.current.partition}:iam::*:role/${role}"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceOrgID"
      values   = [data.aws_organizations_organization.current.id]
    }
  }
}

resource "aws_iam_role_policy" "zone_b_account" {
  for_each = local.zone_b_roles

  name   = "zone-b-account"
  role   = aws_iam_role.zone_b[each.key].id
  policy = data.aws_iam_policy_document.zone_b_account[each.key].json
}

data "aws_iam_policy_document" "zone_b_state" {
  statement {
    sid       = "ListZoneBState"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${local.zone_b_state}*"]
    }
  }

  statement {
    sid       = "KeepZoneBState"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.state.arn}/${local.zone_b_state}"]
  }

  statement {
    sid       = "LockZoneBState"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.state.arn}/${local.zone_b_state}.tflock"]
  }

  statement {
    sid       = "UseStateKey"
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey", "kms:DescribeKey"]
    resources = [aws_kms_key.state.arn]
  }

  statement {
    sid       = "ReadTheSealedDraw"
    actions   = ["sts:AssumeRole"]
    resources = ["arn:${data.aws_partition.current.partition}:iam::${local.account_id}:role/lab-seed-reader"]
  }
}

resource "aws_iam_role_policy" "zone_b_state" {
  name   = "zone-b-builds"
  role   = aws_iam_role.zone_b["build"].id
  policy = data.aws_iam_policy_document.zone_b_state.json
}
