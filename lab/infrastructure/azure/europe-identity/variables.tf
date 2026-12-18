variable "subscription_id" {
  description = "Azure subscription that hosts Orvessa Europe B.V."
  type        = string

  validation {
    condition     = can(regex("^[0-9a-fA-F-]{36}$", var.subscription_id))
    error_message = "Provide the subscription ID as a GUID."
  }
}

variable "platform_resource_group" {
  description = "Resource group for what Zone D keeps while it is off, created by the foundation stack."
  type        = string
  default     = "rg-orvessa-europe-platform"
}

variable "staff" {
  description = "Orvessa Europe staff from the workforce dataset who sign in to the settlement service in Azure, with their application role."
  type = map(object({
    name = string
    role = string
  }))

  default = {
    "anouk.hendriks" = { name = "Anouk Hendriks", role = "Settlement.Prepare" }
    "sanne.vandijk"  = { name = "Sanne van Dijk", role = "Settlement.Approve" }
    "jan.bakker"     = { name = "Jan Bakker", role = "Settlement.Compliance" }
    "bas.dejong"     = { name = "Bas de Jong", role = "Settlement.Administer" }
  }

  validation {
    condition     = alltrue([for person in values(var.staff) : contains(["Settlement.Prepare", "Settlement.Approve", "Settlement.Compliance", "Settlement.Administer"], person.role)])
    error_message = "Each person needs one of the four settlement roles."
  }
}

variable "contractor_owner_email" {
  description = "Outside address, not an account in the Group's tenant, that is invited as a guest and holds Owner on the subscription (SC-73)."
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[^@+\\s]+@[^@\\s]+\\.[^@\\s]+$", var.contractor_owner_email))
    error_message = "Provide an address without a plus sign, which Entra ID does not accept for guests."
  }
}

variable "contractor_reader_email" {
  description = "Second contractor address, invited as a guest with Reader."
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[^@+\\s]+@[^@\\s]+\\.[^@\\s]+$", var.contractor_reader_email))
    error_message = "Provide an address without a plus sign, which Entra ID does not accept for guests."
  }

  validation {
    condition     = lower(var.contractor_reader_email) != lower(var.contractor_owner_email)
    error_message = "The two contractors need different addresses."
  }
}

variable "running_resource_group" {
  description = "Resource group for what Zone D runs only while it is on, created by the foundation stack."
  type        = string
  default     = "rg-orvessa-europe-running"
}

variable "server_administrators" {
  description = "Staff who sign in to the management server with Entra ID through Bastion."
  type        = set(string)
  default     = ["bas.dejong"]

  validation {
    condition     = alltrue([for person in var.server_administrators : contains(keys(var.staff), person)])
    error_message = "A server administrator must be one of the staff."
  }
}

variable "contractors_may_sign_in" {
  description = "Opens the two guest accounts for an exercise. Leave false at all other times."
  type        = bool
  default     = false
}
