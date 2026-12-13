variable "iso_url" {
  type        = string
  description = "Path or URL of the Windows 11 Enterprise evaluation ISO."
}

variable "iso_checksum" {
  type        = string
  description = "Checksum of the ISO, for example sha256:<hash>. Get it with Get-FileHash in PowerShell."
}

variable "image_index" {
  type        = number
  default     = 1
  description = "Edition index inside install.wim. The Enterprise evaluation ISO has one edition, index 1."
}

variable "minimum_build" {
  type        = number
  default     = 26300
  description = "Oldest Windows build the ISO may contain. The build stops straight after setup if the ISO is older, because updating across feature versions during the build is slow and unreliable."
}

variable "admin_username" {
  type        = string
  default     = "orvessa-localadmin"
  description = "Local administrator created during setup and used by Packer."
}

variable "admin_password" {
  type        = string
  sensitive   = true
  description = "Password for the local administrator. Supply it through the PKR_VAR_admin_password environment variable; it is never stored in the repository."

  validation {
    condition     = length(var.admin_password) >= 14 && !can(regex("[<>&\"']", var.admin_password))
    error_message = "Use at least 14 characters and none of < > & \" ' (the answer file is XML)."
  }
}

variable "vm_name" {
  type        = string
  default     = "win11-base"
  description = "Name of the virtual machine and its folder."
}

variable "output_directory" {
  type        = string
  default     = "output"
  description = "Folder that receives the built virtual machine."
}

variable "cpus" {
  type        = number
  default     = 2
  description = "Virtual CPUs."
}

variable "memory_mb" {
  type        = number
  default     = 4096
  description = "Memory in MB. The laptop run profiles allow 4 GB per Windows 11 machine."
}

variable "build_cpus" {
  type        = number
  default     = 4
  description = "Virtual CPUs while the image builds. Windows updates install much faster with more; the finished machine is set back to cpus."
}

variable "build_memory_mb" {
  type        = number
  default     = 6144
  description = "Memory in MB while the image builds. The cumulative update pushed a 4 GB build to 95% memory and stopped it answering; the finished machine is set back to memory_mb."
}

variable "disk_size_gb" {
  type        = number
  default     = 64
  description = "System disk size in GB; Windows 11 requires at least 64."
}

variable "apply_updates" {
  type        = bool
  default     = true
  description = "Install all available Windows updates. Set to false, with an older ISO, for a machine that is behind on updates."
}

variable "headless" {
  type        = bool
  default     = true
  description = "Build without opening a VMware window. Starting with a window can leave vmrun waiting indefinitely on Windows hosts, so builds run headless; Packer prints a VNC address for watching the screen."
}
