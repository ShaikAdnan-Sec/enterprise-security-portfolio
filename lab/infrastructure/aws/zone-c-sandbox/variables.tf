variable "region" {
  description = "AWS region the sandbox was used in."
  type        = string
  default     = "ap-southeast-5"
}

variable "sandbox_account_id" {
  description = "Account OrvessaPay's engineers were given for experiments."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.sandbox_account_id))
    error_message = "Provide the 12-digit account ID."
  }
}

variable "security_account_id" {
  description = "Account that keeps the logs."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.security_account_id))
    error_message = "Provide the 12-digit account ID."
  }
}

variable "forgotten" {
  description = "Whether the sealed draw selected SC-32. Written by the build from the draw and never shown."
  type        = bool
}
