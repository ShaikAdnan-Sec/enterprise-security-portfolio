variable "subscription_id" {
  description = "Azure subscription that hosts Orvessa Europe B.V."
  type        = string

  validation {
    condition     = can(regex("^[0-9a-fA-F-]{36}$", var.subscription_id))
    error_message = "Provide the subscription ID as a GUID."
  }
}

variable "location" {
  description = "Azure region for Orvessa Europe."
  type        = string
  default     = "swedencentral"
}

variable "allowed_locations" {
  description = "Regions where lab resources may be created."
  type        = list(string)
  default     = ["swedencentral"]
}

variable "allowed_vm_skus" {
  description = "Virtual machine sizes the lab may deploy."
  type        = list(string)
  default     = ["Standard_D2as_v7", "Standard_D2as_v6"]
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
  description = "GitHub environment whose jobs may use the apply identity. Protect it with required reviewers in GitHub."
  type        = string
  default     = "azure-apply"
}

variable "off_environment" {
  description = "GitHub environment whose jobs may switch Zone D off. It has no reviewer, so the nightly check can run unattended; its identity can only remove what runs."
  type        = string
  default     = "azure-off"
}

variable "monthly_budget" {
  description = "Monthly spending limit for the subscription, in the subscription's billing currency."
  type        = number

  validation {
    condition     = var.monthly_budget > 0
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
