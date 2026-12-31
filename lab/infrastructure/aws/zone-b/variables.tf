variable "region" {
  description = "Home region for the lab."
  type        = string
  default     = "ap-southeast-5"
}

variable "zone_b_account_id" {
  description = "The orvessa-zone-b-sendera account."
  type        = string
}

variable "zone_a_account_id" {
  description = "The orvessa-zone-a-datacentre account, whose forest Sendera's trusts."
  type        = string
}

variable "image_account_id" {
  description = "The shared-services account, whose Windows Server image Sendera's servers start from."
  type        = string
}

variable "sendera_image" {
  description = "Name filter of the lab's Windows Server 2025 image that Sendera's servers stay on, never refreshed (SC-25)."
  type        = string
  default     = "orvessa-windows-server-2025-20261229*"

  validation {
    condition     = can(regex("^orvessa-windows-server-2025-[0-9]{8}\\*$", var.sendera_image))
    error_message = "Name one day's build of the lab's Windows Server 2025 image, such as orvessa-windows-server-2025-20261229*."
  }
}
