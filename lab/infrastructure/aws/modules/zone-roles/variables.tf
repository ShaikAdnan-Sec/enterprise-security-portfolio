variable "zone" {
  description = "Zone the roles build and switch off, as used in the lab-switch tag."
  type        = string
}

variable "resource_prefix" {
  description = "Prefix of every IAM role, policy and instance profile the build role may manage."
  type        = string
}

variable "trusted_role_arns" {
  description = "Roles in the management account that may assume the build and the off role, each its own."
  type = object({
    build = string
    off   = string
  })
}

variable "manages_users" {
  description = "Whether the zone has users with keys of its own, which the build role manages and whose keys the off role deletes."
  type        = bool
  default     = false
}
