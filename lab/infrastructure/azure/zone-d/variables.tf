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

variable "platform_resource_group" {
  description = "Resource group for what is kept while Zone D is off."
  type        = string
  default     = "rg-orvessa-europe-platform"
}

variable "running_resource_group" {
  description = "Resource group for everything charged by the hour. It is emptied when Zone D is switched off."
  type        = string
  default     = "rg-orvessa-europe-running"
}

variable "allowlist" {
  description = "Public IPv4 addresses that may reach Orvessa Europe, as single addresses in CIDR form."
  type        = list(string)
  sensitive   = true

  validation {
    condition     = length(var.allowlist) > 0 && alltrue([for cidr in var.allowlist : can(regex("^[1-9][0-9.]+/32$", cidr)) && can(cidrhost(cidr, 0))])
    error_message = "List at least one address, each as a single IPv4 address ending in /32. Ranges and the whole internet are refused."
  }
}

variable "enabled_variants" {
  description = "Variant conditions the sealed draw selected for this zone. Written by the seeding tool, never by hand and never shown in a log."
  type        = list(string)
  sensitive   = true

  validation {
    condition     = alltrue([for id in var.enabled_variants : id == "SC-74"])
    error_message = "This zone has one variant condition."
  }
}

variable "settlement_image" {
  description = "Settlement service image without the registry address, pinned by digest."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9./-]+@sha256:[0-9a-f]{64}$", var.settlement_image))
    error_message = "Pin the image by digest, without the registry address."
  }
}

variable "operations_image" {
  description = "Settlement operations image without the registry address, pinned by digest."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9./-]+@sha256:[0-9a-f]{64}$", var.operations_image))
    error_message = "Pin the image by digest, without the registry address."
  }
}

variable "settlement_client_id" {
  description = "Client ID of the settlement application from the identity stack."
  type        = string
}

variable "build_number" {
  description = "Number of the run that switches Zone D on. It names the management server, because Entra ID refuses to join a rebuilt server under a name it already knows."
  type        = number

  validation {
    condition     = var.build_number > 0 && var.build_number < 100000 && floor(var.build_number) == var.build_number
    error_message = "Use a whole number from 1 to 99999."
  }
}

variable "daily_ingestion_gb" {
  description = "Most log data the workspace accepts in a day, which limits what logs can cost."
  type        = number
  default     = 0.1

  validation {
    condition     = var.daily_ingestion_gb > 0 && var.daily_ingestion_gb <= 0.5
    error_message = "Keep the daily cap at 0.5 GB or less."
  }
}
