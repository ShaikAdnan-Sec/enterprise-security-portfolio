mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::mock-logs" }
  }
}

variables {
  account_id = "111111111111"
  trail_arn  = "arn:aws:cloudtrail:ap-southeast-5:111111111111:trail/orvessapay-test"
  suffix     = "00000000"
}

run "only_the_log_services_of_the_named_account_write" {
  command = apply

  assert {
    condition     = alltrue([for statement in data.aws_iam_policy_document.this.statement : one(statement.principals).type == "Service" if statement.effect != "Deny"])
    error_message = "People and roles get nothing from the archive's own policy."
  }

  assert {
    condition     = alltrue([for statement in data.aws_iam_policy_document.this.statement : alltrue([for resource in statement.resources : strcontains(resource, "/AWSLogs/111111111111/")]) if contains(statement.actions, "s3:PutObject")])
    error_message = "Each service writes under the folder of the named account only."
  }

  assert {
    condition     = one([for statement in data.aws_iam_policy_document.this.statement : one(one(statement.condition).values) if statement.sid == "TheTrailWritesItsLogs"]) == var.trail_arn
    error_message = "Only the environment's own trail may write to its folder."
  }
}

run "the_archive_is_private_and_keeps_replaced_files" {
  command = apply

  assert {
    condition     = aws_s3_bucket_public_access_block.this.block_public_policy && aws_s3_bucket_public_access_block.this.restrict_public_buckets && aws_s3_bucket_versioning.this.versioning_configuration[0].status == "Enabled"
    error_message = "Logs stay private, and a replaced or deleted file can be brought back."
  }
}
