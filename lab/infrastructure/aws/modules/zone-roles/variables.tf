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
