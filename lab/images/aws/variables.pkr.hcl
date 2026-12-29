variable "region" {
  type        = string
  default     = "ap-southeast-5"
  description = "Region where images are built and stored."
}

variable "build_cidr" {
  type        = string
  default     = "172.31.0.0/16"
  description = "Only source allowed by the temporary security group. Builds connect through Session Manager, so no inbound traffic from outside the VPC is needed."

  validation {
    condition     = !contains(["0.0.0.0/0", "::/0"], var.build_cidr)
    error_message = "The build security group must never be open to the whole internet."
  }
}

variable "subnet_id" {
  type        = string
  default     = ""
  description = "Subnet for the build instance. Empty uses the default VPC."
}

variable "assume_role_arn" {
  type        = string
  default     = ""
  description = "Role to assume in the image account, for builds started from the management account."
}

variable "organization_arn" {
  type        = string
  default     = ""
  description = "AWS Organization ARN to share the images with. Empty keeps them in the build account only."
}

variable "windows_server_ami_name" {
  type        = string
  default     = "Windows_Server-2025-English-Full-Base-*"
  description = "Name filter for the Amazon Windows Server 2025 base image. Narrow it to a date to build an image that is behind on updates."
}

variable "rhel_ami_name" {
  type        = string
  default     = "RHEL-10.*_HVM-*-x86_64-*-Hourly2-GP3"
  description = "Name filter for the Red Hat Enterprise Linux 10 image published by Red Hat."
}

variable "ubuntu_ami_name" {
  type        = string
  default     = "ubuntu/images/hvm-ssd-gp3/ubuntu-resolute-26.04-amd64-server-*"
  description = "Name filter for the Ubuntu 26.04 LTS image published by Canonical."
}

variable "image_version" {
  type        = string
  default     = ""
  description = "Version stamp for image names. Empty uses the build time."
}

variable "kms_key_id" {
  type        = string
  default     = ""
  description = "KMS key that encrypts the images. It must allow use by the accounts the images are shared with. Empty leaves the images unencrypted; instances still encrypt their volumes at launch."
}

variable "instance_profile" {
  type        = string
  default     = "orvessa-image-build"
  description = "Instance profile of the build instance, made by the images identity stack with the Session Manager actions only."
}
