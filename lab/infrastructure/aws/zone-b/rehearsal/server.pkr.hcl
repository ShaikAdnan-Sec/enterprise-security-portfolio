packer {
  required_version = ">= 1.11.0"

  required_plugins {
    vmware = {
      version = "~> 2.1"
      source  = "github.com/vmware/vmware"
    }
  }
}

variable "iso_url" {
  type        = string
  description = "Path of the Windows Server 2025 evaluation ISO."
}

variable "iso_checksum" {
  type        = string
  description = "Checksum of the ISO, for example sha256:<hash>."
}

variable "vm_name" {
  type        = string
  description = "Name of the rehearsal machine, which becomes its folder."
}

variable "output_directory" {
  type        = string
  description = "Folder that holds the rehearsal machines, outside the repository."
}

variable "image_index" {
  type        = number
  default     = 4
  description = "Edition in install.wim: 4 is Windows Server 2025 Datacenter Evaluation with the Desktop Experience, the edition of Amazon's Full-Base image."
}

variable "admin_password" {
  type        = string
  sensitive   = true
  description = "Password of the rehearsal's local administrator, made by rehearse.py for this rehearsal only."

  validation {
    condition     = length(var.admin_password) >= 14 && !can(regex("[<>&\"']", var.admin_password))
    error_message = "Use at least 14 characters and none of < > & \" ' (the answer file is XML)."
  }
}

locals {
  answer_file = templatefile("${path.root}/autounattend.pkrtpl.xml", {
    image_index    = var.image_index
    admin_password = var.admin_password
  })
}

source "vmware-iso" "server" {
  iso_url              = var.iso_url
  iso_checksum         = var.iso_checksum
  vm_name              = var.vm_name
  display_name         = var.vm_name
  output_directory     = "${var.output_directory}/${var.vm_name}"
  guest_os_type        = "windows2022srvNext-64"
  version              = 21
  firmware             = "efi"
  cpus                 = 2
  memory               = 2560
  disk_size            = 40960
  disk_adapter_type    = "nvme"
  network              = "nat"
  network_adapter_type = "e1000e"
  headless             = true
  boot_wait            = "1s"
  boot_command         = ["<spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar>"]
  communicator         = "winrm"
  winrm_username       = "orvessa-rehearsal"
  winrm_password       = var.admin_password
  winrm_timeout        = "2h"
  tools_mode           = "upload"
  tools_upload_flavor  = "windows"
  tools_upload_path    = "C:/Windows/Temp/vmware-tools.iso"
  shutdown_command     = "shutdown /s /t 5 /f"
  shutdown_timeout     = "15m"
  floppy_files         = ["${path.root}/enable-winrm.ps1"]

  floppy_content = {
    "autounattend.xml" = local.answer_file
  }

  vmx_data_post = {
    "ethernet1.present"        = "TRUE"
    "ethernet1.connectionType" = "pvn"
    "ethernet1.pvnID"          = "52 4f 52 56 45 53 53 41-52 45 48 45 41 52 53 45"
    "ethernet1.virtualDev"     = "e1000e"
    "ethernet1.addressType"    = "generated"
  }
}

build {
  name    = "orvessa-zone-b-rehearsal"
  sources = ["source.vmware-iso.server"]

  provisioner "powershell" {
    script = "${path.root}/../../../../images/windows-11/scripts/install-vmware-tools.ps1"
  }

  provisioner "windows-restart" {
    restart_timeout = "30m"
  }

  provisioner "powershell" {
    inline = [
      "$ErrorActionPreference = 'Stop'",
      "$version = Get-ItemProperty -Path 'HKLM:\\Software\\Microsoft\\Windows NT\\CurrentVersion'",
      "if ($version.CurrentBuild -ne '26100' -or $version.EditionID -notlike 'ServerDatacenter*' -or $version.InstallationType -ne 'Server') { throw \"This is $($version.ProductName) $($version.InstallationType) build $($version.CurrentBuild), not Windows Server 2025 Datacenter with the Desktop Experience\" }",
      "Write-Output \"$($version.ProductName) $($version.CurrentBuild).$($version.UBR)\"",
    ]
  }
}
