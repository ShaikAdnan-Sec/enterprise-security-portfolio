variable "region" {
  description = "Home region for the lab."
  type        = string
  default     = "ap-southeast-5"
}

variable "zone_a_account_id" {
  description = "The orvessa-zone-a-datacentre account."
  type        = string
}

variable "image_account_id" {
  description = "The shared-services account, whose Windows Server image the domain controllers start from."
  type        = string
}

variable "security_account_id" {
  description = "The security account, whose monitoring platform the domain controllers send their logs to."
  type        = string
}
