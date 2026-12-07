variable "region" {
  description = "Home region for the lab and the Terraform state bucket."
  type        = string
  default     = "ap-southeast-5"
}

variable "github_repository" {
  description = "GitHub repository allowed to deploy, as owner/name."
  type        = string
  default     = "ShaikAdnan-Sec/enterprise-security-portfolio"
}

variable "apply_environment" {
  description = "GitHub environment whose jobs may assume the apply role. Protect it with required reviewers in GitHub."
  type        = string
  default     = "aws-apply"
}

variable "monthly_budget_usd" {
  description = "Monthly spending limit for the whole AWS Organization, in US dollars."
  type        = number

  validation {
    condition     = var.monthly_budget_usd > 0
    error_message = "The budget must be greater than zero."
  }
}

variable "alert_email" {
  description = "Email address that receives budget alerts."
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "Provide a valid email address."
  }
}
