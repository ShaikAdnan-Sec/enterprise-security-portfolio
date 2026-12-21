locals {
  documents = {
    documents = "orvessapay-kyc-${local.suffix}"
    exports   = "orvessapay-kyc-exports-${local.suffix}"
  }
}

resource "aws_s3_bucket" "kyc" {
  for_each = local.documents

  bucket = each.value
}

resource "aws_s3_bucket_ownership_controls" "kyc" {
  for_each = local.documents

  bucket = aws_s3_bucket.kyc[each.key].id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "kyc" {
  for_each = local.documents

  bucket = aws_s3_bucket.kyc[each.key].id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "kyc" {
  for_each = local.documents

  bucket = aws_s3_bucket.kyc[each.key].id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "kyc" {
  for_each = local.documents

  bucket = aws_s3_bucket.kyc[each.key].id

  rule {
    id     = "drop-replaced-versions"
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

resource "aws_s3_bucket_public_access_block" "kyc" {
  for_each = local.documents

  bucket                  = aws_s3_bucket.kyc[each.key].id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = each.key == "documents"
  restrict_public_buckets = each.key == "documents"
}

data "aws_iam_policy_document" "kyc" {
  for_each = local.documents

  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.kyc[each.key].arn, "${aws_s3_bucket.kyc[each.key].arn}/*"]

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

  dynamic "statement" {
    for_each = each.key == "exports" ? ["partners"] : []

    content {
      sid       = "PartnersCollectTheirExports"
      actions   = ["s3:GetObject", "s3:ListBucket"]
      resources = [aws_s3_bucket.kyc[each.key].arn, "${aws_s3_bucket.kyc[each.key].arn}/*"]

      principals {
        type        = "*"
        identifiers = ["*"]
      }

      condition {
        test     = "IpAddress"
        variable = "aws:SourceIp"
        values   = local.reachable
      }
    }
  }
}

resource "aws_s3_bucket_policy" "kyc" {
  for_each = local.documents

  bucket = aws_s3_bucket.kyc[each.key].id
  policy = data.aws_iam_policy_document.kyc[each.key].json

  depends_on = [aws_s3_bucket_public_access_block.kyc]
}
