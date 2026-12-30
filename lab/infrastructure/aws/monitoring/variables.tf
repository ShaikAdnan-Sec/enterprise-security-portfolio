variable "region" {
  description = "AWS region the monitoring platform runs in."
  type        = string
  default     = "ap-southeast-5"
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
  description = "Public IPv4 addresses of the analysts who may reach Kibana, as single addresses in CIDR form."
  type        = list(string)
  sensitive   = true

  validation {
    condition     = length(var.allowlist) > 0 && alltrue([for cidr in var.allowlist : can(regex("^[1-9][0-9.]+/32$", cidr)) && can(cidrhost(cidr, 0))])
    error_message = "List at least one address, each as a single IPv4 address ending in /32. Ranges and the whole internet are refused."
  }
}

variable "build_role" {
  description = "Role in the security account the build assumes: the monitoring build role, or the account's administrator role for the one-off adoption from the laptop."
  type        = string
  default     = "lab-monitoring-build"

  validation {
    condition     = contains(["lab-monitoring-build", "OrganizationAccountAccessRole"], var.build_role)
    error_message = "Use the monitoring build role, or the administrator role for the adoption."
  }
}
