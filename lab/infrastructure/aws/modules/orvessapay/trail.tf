resource "aws_cloudtrail" "this" {
  name                          = var.trail
  s3_bucket_name                = var.log_bucket.id
  is_multi_region_trail         = true
  include_global_service_events = true
  enable_log_file_validation    = true
}
