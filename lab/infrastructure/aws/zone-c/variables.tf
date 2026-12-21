variable "region" {
  description = "AWS region OrvessaPay runs in."
  type        = string
  default     = "ap-southeast-5"
}

variable "production_account_id" {
  description = "Account that holds OrvessaPay's production environment."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.production_account_id))
    error_message = "Provide the 12-digit account ID."
  }
}

variable "security_account_id" {
  description = "Account that keeps the logs and runs the monitoring platform."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.security_account_id))
    error_message = "Provide the 12-digit account ID."
  }
}

variable "allowlist" {
  description = "Public IPv4 addresses that may reach OrvessaPay, as single addresses in CIDR form."
  type        = list(string)
  sensitive   = true

  validation {
    condition     = length(var.allowlist) > 0 && alltrue([for cidr in var.allowlist : can(regex("^[1-9][0-9.]+/32$", cidr)) && can(cidrhost(cidr, 0))])
    error_message = "List at least one address, each as a single IPv4 address ending in /32. Ranges and the whole internet are refused."
  }
}

variable "runner" {
  description = "Address of the build machine while it deploys and tests, as a single address in CIDR form. Empty once the build is over."
  type        = list(string)
  sensitive   = true
  default     = []

  validation {
    condition     = length(var.runner) <= 1 && alltrue([for cidr in var.runner : can(regex("^[1-9][0-9.]+/32$", cidr)) && can(cidrhost(cidr, 0))])
    error_message = "Name one address at most, as a single IPv4 address ending in /32."
  }
}

variable "kubernetes_version" {
  description = "EKS version, in standard support. The local test cluster runs the same one."
  type        = string
  default     = "1.37"
}
