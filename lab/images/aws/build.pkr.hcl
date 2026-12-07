build {
  name = "orvessa-aws"

  sources = [
    "source.amazon-ebs.windows_server_2025",
    "source.amazon-ebs.rhel_10",
    "source.amazon-ebs.ubuntu_2604",
  ]

  provisioner "powershell" {
    only   = ["amazon-ebs.windows_server_2025"]
    script = "${path.root}/scripts/windows-server-baseline.ps1"

    environment_vars = [
      "IMAGE_NAME=${source.name}",
      "IMAGE_VERSION=${local.version}",
      "SOURCE_AMI=${build.SourceAMI}",
      "SOURCE_AMI_NAME=${build.SourceAMIName}",
    ]
  }

  provisioner "powershell" {
    only   = ["amazon-ebs.windows_server_2025"]
    script = "${path.root}/scripts/windows-server-generalize.ps1"
  }

  provisioner "shell" {
    only            = ["amazon-ebs.rhel_10", "amazon-ebs.ubuntu_2604"]
    script          = "${path.root}/scripts/linux-baseline.sh"
    execute_command = "chmod +x {{ .Path }}; sudo env {{ .Vars }} {{ .Path }}"

    environment_vars = [
      "IMAGE_NAME=${source.name}",
      "IMAGE_VERSION=${local.version}",
      "SOURCE_AMI=${build.SourceAMI}",
      "SOURCE_AMI_NAME=${build.SourceAMIName}",
    ]
  }

  provisioner "shell" {
    only            = ["amazon-ebs.rhel_10", "amazon-ebs.ubuntu_2604"]
    script          = "${path.root}/scripts/linux-generalize.sh"
    execute_command = "chmod +x {{ .Path }}; sudo env {{ .Vars }} {{ .Path }}"
  }

  post-processor "manifest" {
    output     = "${path.root}/manifest.json"
    strip_path = true

    custom_data = {
      version = local.version
    }
  }
}
