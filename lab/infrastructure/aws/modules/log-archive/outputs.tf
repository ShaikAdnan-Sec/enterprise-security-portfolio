output "bucket" {
  description = "The archive, once its policy lets the log services write."
  value = {
    id  = aws_s3_bucket.this.id
    arn = aws_s3_bucket.this.arn
  }

  depends_on = [aws_s3_bucket_policy.this]
}
