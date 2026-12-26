variable "account_id" {
  description = "Account whose logs are kept."
  type        = string
}

variable "trail_arn" {
  description = "Trail that may write to the archive."
  type        = string
}

variable "suffix" {
  description = "Ending that makes the bucket's name unique."
  type        = string
}
