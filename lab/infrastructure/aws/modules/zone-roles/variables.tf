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

variable "more_trusted_role_arns" {
  description = "Further roles that may assume the build and the off role, for a platform that several zones switch on."
  type = object({
    build = list(string)
    off   = list(string)
  })
  default = {
    build = []
    off   = []
  }
}

variable "user_path" {
  description = "IAM path of users the build role also manages, none of which lives for a session only."
  type        = string
  default     = null

  validation {
    condition     = var.user_path == null || can(regex("^/[a-z]+/$", var.user_path))
    error_message = "Give a path such as /engineers/."
  }
}

variable "manages_identities" {
  description = "Whether the build role may manage roles, policies and instance profiles that start with the prefix. A role that only builds storage needs none."
  type        = bool
  default     = true
}

variable "session_user" {
  description = "User whose keys live for one session only, which the off role deletes. A zone that has one also has users the build role manages."
  type        = string
  default     = null
}

variable "deletes_secrets" {
  description = "Whether the zone keeps secrets for one session, which its off role then deletes by their tag."
  type        = bool
  default     = false
}
