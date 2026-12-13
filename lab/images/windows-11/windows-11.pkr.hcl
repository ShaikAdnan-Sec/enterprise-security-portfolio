locals {
  version = formatdate("YYYYMMDDhhmm", timestamp())

  answer_file = templatefile("${path.root}/answer/autounattend.pkrtpl.xml", {
    image_index    = var.image_index
    admin_username = var.admin_username
    admin_password = var.admin_password
  })

  update_filters = var.apply_updates ? [
    "exclude:$_.Title -like '*Preview*'",
    "exclude:$_.Type -eq 2",
    "exclude:$_.InstallationBehavior.CanRequestUserInput",
    "include:$true",
  ] : ["exclude:$true"]
}

source "vmware-iso" "windows_11" {
  iso_url              = var.iso_url
  iso_checksum         = var.iso_checksum
  vm_name              = var.vm_name
  display_name         = var.vm_name
  output_directory     = "${var.output_directory}/${var.vm_name}"
  guest_os_type        = "windows11-64"
  version              = 21
  firmware             = "efi-secure"
  cpus                 = var.build_cpus
  memory               = var.build_memory_mb
  disk_size            = var.disk_size_gb * 1024
  disk_adapter_type    = "nvme"
  network              = "nat"
  network_adapter_type = "e1000e"
  headless             = var.headless
  boot_wait            = "1s"
  boot_command         = ["<spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar><wait1s><spacebar>"]
  communicator         = "winrm"
  winrm_username       = var.admin_username
  winrm_password       = var.admin_password
  winrm_timeout        = "3h"
  tools_mode           = "upload"
  tools_upload_flavor  = "windows"
  tools_upload_path    = "C:/Windows/Temp/vmware-tools.iso"
  shutdown_command     = "powershell -NoProfile -ExecutionPolicy Bypass -File A:\\run-sysprep.ps1"
  shutdown_timeout     = "30m"
  snapshot_name        = "base"
  floppy_files         = ["${path.root}/scripts/enable-winrm.ps1", "${path.root}/scripts/run-sysprep.ps1", "${path.root}/answer/sysprep-unattend.xml"]

  floppy_content = {
    "autounattend.xml" = local.answer_file
  }

  vmx_data_post = {
    "managedvm.autoAddVTPM" = "software"
    "memsize"               = "${var.memory_mb}"
    "numvcpus"              = "${var.cpus}"
  }
}

build {
  name    = "orvessa-windows-11"
  sources = ["source.vmware-iso.windows_11"]

  provisioner "powershell" {
    script           = "${path.root}/scripts/check-build.ps1"
    environment_vars = ["MINIMUM_BUILD=${var.minimum_build}"]
  }

  provisioner "powershell" {
    script = "${path.root}/scripts/install-vmware-tools.ps1"
  }

  provisioner "windows-restart" {
    restart_timeout = "30m"
  }

  provisioner "windows-update" {
    search_criteria    = "IsInstalled=0"
    filters            = local.update_filters
    update_limit       = 25
    update_max_retries = 120
  }

  provisioner "powershell" {
    script = "${path.root}/scripts/baseline.ps1"

    environment_vars = [
      "IMAGE_NAME=${source.name}",
      "IMAGE_VERSION=${local.version}",
      "APPLY_UPDATES=${var.apply_updates}",
    ]
  }

  provisioner "powershell" {
    script           = "${path.root}/scripts/prepare-sysprep.ps1"
    environment_vars = ["APPLY_UPDATES=${var.apply_updates}"]
  }
}
