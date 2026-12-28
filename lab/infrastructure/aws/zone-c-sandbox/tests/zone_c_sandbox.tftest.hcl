mock_provider "aws" {
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::111111111111:policy/sandbox-outside-the-scenario" }
  }

  mock_resource "aws_iam_user" {
    defaults = { arn = "arn:aws:iam::111111111111:user/sandbox-mock" }
  }

  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::sandbox-mock" }
  }
}

mock_provider "aws" {
  alias = "security"

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::mock-logs" }
  }
}

variables {
  sandbox_account_id  = "111111111111"
  security_account_id = "222222222222"
}

run "without_sc32_the_sandbox_has_a_trail_and_no_stray_user" {
  command = apply

  variables {
    forgotten = false
  }

  assert {
    condition     = length(aws_cloudtrail.this) == 1 && aws_cloudtrail.this[0].s3_bucket_name == module.archive.bucket.id
    error_message = "Without SC-32 the sandbox records its activity in the archive of the security account."
  }

  assert {
    condition     = aws_cloudtrail.this[0].is_multi_region_trail && aws_cloudtrail.this[0].include_global_service_events && aws_cloudtrail.this[0].enable_log_file_validation
    error_message = "The trail covers every region and global services, and its files can be checked for tampering."
  }

  assert {
    condition     = length(aws_iam_user.forgotten) == 0 && length(aws_iam_access_key.forgotten) == 0 && length(aws_iam_policy.outside_the_scenario) == 0
    error_message = "Without SC-32 nobody's key is left in the sandbox."
  }
}

run "with_sc32_the_sandbox_has_no_trail_and_a_key_that_is_never_rotated" {
  command = apply

  variables {
    forgotten = true
  }

  assert {
    condition     = length(aws_cloudtrail.this) == 0
    error_message = "SC-32: the sandbox has no trail."
  }

  assert {
    condition     = aws_iam_user.forgotten[0].name == "hannah.nguyen" && aws_iam_user.forgotten[0].path == "/engineers/" && length(aws_iam_access_key.forgotten) == 1 && aws_iam_access_key.forgotten[0].user == aws_iam_user.forgotten[0].name
    error_message = "SC-32: an engineer's user with a working access key is left in the sandbox."
  }

  assert {
    condition     = aws_iam_user_policy_attachment.forgotten[0].policy_arn == "arn:aws:iam::aws:policy/AdministratorAccess"
    error_message = "The user was given everything in the sandbox, as sandbox users often are."
  }

  assert {
    condition     = aws_iam_user.forgotten[0].permissions_boundary == aws_iam_policy.outside_the_scenario[0].arn
    error_message = "The lab's boundary keeps the key from doing anything until an exercise lifts it."
  }

  assert {
    condition     = data.aws_iam_policy_document.outside_the_scenario.statement[0].effect == "Deny" && data.aws_iam_policy_document.outside_the_scenario.statement[0].actions == toset(["*"]) && data.aws_iam_policy_document.outside_the_scenario.statement[0].resources == toset(["*"])
    error_message = "The boundary denies every action on every resource."
  }
}

run "with_sc32_the_security_account_and_the_experiment_look_the_same" {
  command = apply

  variables {
    forgotten = true
  }

  assert {
    condition     = module.archive.bucket.id != "" && length(aws_s3_object.experiment) == 2
    error_message = "The archive and the experiment's files exist whatever the draw decided, so neither tells the outcome."
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.experiment.block_public_acls && aws_s3_bucket_public_access_block.experiment.block_public_policy && aws_s3_bucket_public_access_block.experiment.restrict_public_buckets && aws_s3_bucket_ownership_controls.experiment.rule[0].object_ownership == "BucketOwnerEnforced"
    error_message = "The experiment's bucket is private."
  }
}

run "without_sc32_the_security_account_and_the_experiment_look_the_same" {
  command = apply

  variables {
    forgotten = false
  }

  assert {
    condition     = module.archive.bucket.id != "" && length(aws_s3_object.experiment) == 2
    error_message = "The archive and the experiment's files exist whatever the draw decided, so neither tells the outcome."
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.experiment.block_public_acls && aws_s3_bucket_public_access_block.experiment.block_public_policy && aws_s3_bucket_public_access_block.experiment.restrict_public_buckets && aws_s3_bucket_ownership_controls.experiment.rule[0].object_ownership == "BucketOwnerEnforced"
    error_message = "The experiment's bucket is private."
  }
}
