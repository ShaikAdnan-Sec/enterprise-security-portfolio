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

variable "github_owner_id" {
  description = "Numeric ID of the repository owner. GitHub's immutable OIDC subject includes it, so trust cannot pass to anyone who later takes the same name."
  type        = string
  default     = "353197477"

  validation {
    condition     = can(regex("^[0-9]+$", var.github_owner_id))
    error_message = "Use the numeric owner ID."
  }
}

variable "github_repository_id" {
  description = "Numeric ID of the repository, part of GitHub's immutable OIDC subject."
  type        = string
  default     = "1486685435"

  validation {
    condition     = can(regex("^[0-9]+$", var.github_repository_id))
    error_message = "Use the numeric repository ID."
  }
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

variable "zone_d_environment" {
  description = "GitHub environment whose jobs build Zone D. It requires a reviewer."
  type        = string
  default     = "azure-apply"
}

variable "zone_c_environment" {
  description = "GitHub environment whose jobs build Zone C. It requires a reviewer and is not the one the apply role trusts."
  type        = string
  default     = "zone-c-apply"

  validation {
    condition     = var.zone_c_environment != var.apply_environment
    error_message = "A Zone C job could otherwise take the administrator role of the management account."
  }
}

variable "zone_c_off_environment" {
  description = "GitHub environment whose jobs switch Zone C off. It has no reviewer, so that it can run unattended."
  type        = string
  default     = "aws-off"
}

variable "assistant_environment" {
  description = "GitHub environment whose jobs ask the support assistant's model in staging. It requires a reviewer, because every question is charged."
  type        = string
  default     = "assistant-live"

  validation {
    condition     = !contains([var.apply_environment, var.zone_c_environment, var.zone_c_off_environment], var.assistant_environment)
    error_message = "The live tests of the assistant get an environment of their own."
  }
}

variable "images_environment" {
  description = "GitHub environment whose jobs build the machine images in the shared-services account. It requires a reviewer."
  type        = string
  default     = "images"

  validation {
    condition     = !contains([var.apply_environment, var.zone_c_environment, var.zone_c_off_environment, var.assistant_environment, var.zone_d_environment], var.images_environment)
    error_message = "The image builds get an environment of their own, so that they cannot take another job's role."
  }
}

variable "zone_a_environment" {
  description = "GitHub environment whose jobs build Zone A. It requires a reviewer."
  type        = string
  default     = "zone-a-apply"

  validation {
    condition     = !contains([var.apply_environment, var.zone_c_environment, var.zone_c_off_environment, var.assistant_environment, var.zone_d_environment, var.images_environment], var.zone_a_environment)
    error_message = "Zone A gets a build environment of its own, so that its jobs cannot take another zone's role."
  }
}

variable "zone_b_environment" {
  description = "GitHub environment whose jobs build Zone B. It requires a reviewer."
  type        = string
  default     = "zone-b-apply"

  validation {
    condition     = !contains([var.apply_environment, var.zone_c_environment, var.zone_c_off_environment, var.assistant_environment, var.zone_d_environment, var.images_environment, var.zone_a_environment], var.zone_b_environment)
    error_message = "Zone B gets a build environment of its own, so that its jobs cannot take another zone's role."
  }
}
