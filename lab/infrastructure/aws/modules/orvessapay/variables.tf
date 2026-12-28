variable "name" {
  description = "Name of the environment's cluster, database, load balancer and network."
  type        = string
}

variable "region" {
  description = "AWS region the environment runs in."
  type        = string
}

variable "account_id" {
  description = "Account that holds the environment."
  type        = string
}

variable "suffix" {
  description = "Ending that makes bucket names unique."
  type        = string
}

variable "domain" {
  description = "Domain the platform's names belong to."
  type        = string
}

variable "network" {
  description = "Address range of the environment, a /16."
  type        = string

  validation {
    condition     = can(regex("/16$", var.network)) && can(cidrhost(var.network, 0))
    error_message = "Give the environment a /16 network."
  }
}

variable "trail" {
  description = "Name of the account's CloudTrail trail."
  type        = string
}

variable "log_bucket" {
  description = "Archive in the security account that receives the environment's logs."
  type = object({
    id  = string
    arn = string
  })
}

variable "reachable" {
  description = "Single addresses in CIDR form that may reach the platform, the cluster's API and the exports."
  type        = list(string)
  sensitive   = true
}

variable "kubernetes_version" {
  description = "EKS version, in standard support."
  type        = string
}

variable "nodes" {
  description = "Type and number of the worker nodes."
  type = object({
    type  = string
    count = number
  })
}

variable "database_class" {
  description = "Size of the PostgreSQL instance."
  type        = string
}

variable "firewall" {
  description = "Whether the public load balancer sits behind AWS WAF with AWS's managed rules, as OrvessaPay's IT states for its public API."
  type        = bool
  default     = false
}

variable "switch" {
  description = "Value of the lab-switch tag, without which the switch-off may delete nothing."
  type        = string
}

variable "tags" {
  description = "Tags for the disks, which the provider's default tags do not reach."
  type        = map(string)
}
