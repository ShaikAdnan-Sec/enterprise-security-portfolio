variable "region" {
  description = "Home region for the lab."
  type        = string
  default     = "ap-southeast-5"
}

variable "allowed_regions" {
  description = "Regions where lab resources may be created. Global services are exempt."
  type        = list(string)
  default     = ["ap-southeast-5", "ap-southeast-1", "us-east-1"]
}

variable "allowed_instance_types" {
  description = "EC2 instance type patterns the lab may launch."
  type        = list(string)
  default     = ["t3.*", "t4g.*"]
}

variable "allowed_db_instance_classes" {
  description = "RDS instance class patterns the lab may launch."
  type        = list(string)
  default     = ["db.t3.*", "db.t4g.*"]
}

variable "owner_email" {
  description = "Mailbox that supports plus addressing. Each member account gets a unique address derived from it."
  type        = string

  validation {
    condition     = can(regex("^[^@+\\s]+@[^@\\s]+\\.[^@\\s]+$", var.owner_email))
    error_message = "Provide a valid email address without a plus sign."
  }
}

variable "alert_email" {
  description = "Email address that receives per-account budget alerts."
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "Provide a valid email address."
  }
}

variable "accounts" {
  description = "Member accounts, the organizational unit each belongs to, its lab zone and its monthly budget in US dollars."
  type = map(object({
    ou         = string
    zone       = string
    budget_usd = number
  }))

  default = {
    security = {
      ou         = "security"
      zone       = "shared"
      budget_usd = 60
    }
    shared-services = {
      ou         = "infrastructure"
      zone       = "shared"
      budget_usd = 10
    }
    zone-a-datacentre = {
      ou         = "group"
      zone       = "a"
      budget_usd = 70
    }
    zone-b-sendera = {
      ou         = "sendera"
      zone       = "b"
      budget_usd = 25
    }
    zone-c-prod = {
      ou         = "orvessapay"
      zone       = "c"
      budget_usd = 60
    }
    zone-c-staging = {
      ou         = "orvessapay"
      zone       = "c"
      budget_usd = 15
    }
    sandbox = {
      ou         = "sandbox"
      zone       = "c"
      budget_usd = 5
    }
  }

  validation {
    condition = alltrue([
      for account in values(var.accounts) :
      contains(["security", "infrastructure", "group", "sendera", "orvessapay", "sandbox"], account.ou)
    ])
    error_message = "Each account must name one of the defined organizational units."
  }

  validation {
    condition     = alltrue([for account in values(var.accounts) : contains(["shared", "a", "b", "c", "d"], account.zone)])
    error_message = "Each account zone must be shared, a, b, c or d."
  }
}

variable "waiting_accounts" {
  description = "Accounts AWS does not allow yet because the organization is at its account limit. They are left out until the limit is raised."
  type        = set(string)
  default     = []

  validation {
    condition     = length(setsubtract(var.waiting_accounts, keys(var.accounts))) == 0
    error_message = "Each waiting account must be a key of accounts."
  }
}
