data "aws_partition" "current" {}

locals {
  trail  = "sandbox"
  owner  = "hannah.nguyen"
  suffix = substr(sha256(var.sandbox_account_id), 0, 8)
  arn    = "arn:${data.aws_partition.current.partition}"

  tags = {
    lab-zone    = "c"
    lab-phase   = "1"
    lab-stack   = "aws-zone-c-sandbox"
    lab-managed = "terraform"
  }
}

module "archive" {
  source = "../modules/log-archive"

  providers = {
    aws = aws.security
  }

  account_id = var.sandbox_account_id
  trail_arn  = "${local.arn}:cloudtrail:${var.region}:${var.sandbox_account_id}:trail/${local.trail}"
  suffix     = local.suffix
}

resource "aws_s3_bucket" "experiment" {
  bucket = "sandbox-settlement-reports-${local.suffix}"
}

resource "aws_s3_bucket_public_access_block" "experiment" {
  bucket                  = aws_s3_bucket.experiment.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "experiment" {
  bucket = aws_s3_bucket.experiment.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_versioning" "experiment" {
  bucket = aws_s3_bucket.experiment.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "experiment" {
  bucket = aws_s3_bucket.experiment.id

  rule {
    id     = "drop-old-versions"
    status = "Enabled"

    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 30
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

resource "aws_s3_object" "experiment" {
  for_each = fileset("${path.module}/files", "**")

  bucket       = aws_s3_bucket.experiment.id
  key          = each.value
  source       = "${path.module}/files/${each.value}"
  etag         = filemd5("${path.module}/files/${each.value}")
  content_type = endswith(each.value, ".csv") ? "text/csv" : "text/plain"
}

resource "aws_cloudtrail" "this" {
  count = var.forgotten ? 0 : 1

  name                          = local.trail
  s3_bucket_name                = module.archive.bucket.id
  is_multi_region_trail         = true
  include_global_service_events = true
  enable_log_file_validation    = true
}

data "aws_iam_policy_document" "outside_the_scenario" {
  statement {
    sid       = "NothingOutsideAnExercise"
    effect    = "Deny"
    actions   = ["*"]
    resources = ["*"]
  }
}

resource "aws_iam_policy" "outside_the_scenario" {
  count = var.forgotten ? 1 : 0

  name        = "sandbox-outside-the-scenario"
  description = "Boundary of the user left in the sandbox. It allows nothing until an exercise lifts it"
  policy      = data.aws_iam_policy_document.outside_the_scenario.json
}

resource "aws_iam_user" "forgotten" {
  count = var.forgotten ? 1 : 0

  name                 = local.owner
  path                 = "/engineers/"
  permissions_boundary = aws_iam_policy.outside_the_scenario[0].arn
}

resource "aws_iam_user_policy_attachment" "forgotten" {
  count = var.forgotten ? 1 : 0

  user       = aws_iam_user.forgotten[0].name
  policy_arn = "${local.arn}:iam::aws:policy/AdministratorAccess"
}

resource "aws_iam_access_key" "forgotten" {
  count = var.forgotten ? 1 : 0

  user = aws_iam_user.forgotten[0].name
}
