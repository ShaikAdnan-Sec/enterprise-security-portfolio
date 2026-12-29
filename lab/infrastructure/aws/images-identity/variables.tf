variable "region" {
  description = "Home region for the lab, where the images are built."
  type        = string
  default     = "ap-southeast-5"
}

variable "instance_types" {
  description = "The only sizes a build instance may have."
  type        = list(string)
  default     = ["t3.small", "t3.medium"]
}
