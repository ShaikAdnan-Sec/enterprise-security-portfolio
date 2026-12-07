locals {
  version    = var.image_version != "" ? var.image_version : formatdate("YYYYMMDDhhmm", timestamp())
  share_with = var.organization_arn == "" ? [] : [var.organization_arn]
  encrypt    = var.kms_key_id != ""

  tags = {
    lab-zone      = "shared"
    lab-phase     = "1"
    lab-managed   = "packer"
    image-version = local.version
  }

  ssm_actions = [
    "ssm:UpdateInstanceInformation",
    "ssmmessages:CreateControlChannel",
    "ssmmessages:CreateDataChannel",
    "ssmmessages:OpenControlChannel",
    "ssmmessages:OpenDataChannel",
    "ec2messages:AcknowledgeMessage",
    "ec2messages:DeleteMessage",
    "ec2messages:FailMessage",
    "ec2messages:GetEndpoint",
    "ec2messages:GetMessages",
    "ec2messages:SendReply",
  ]
}

source "amazon-ebs" "windows_server_2025" {
  region                                = var.region
  instance_type                         = "t3.medium"
  subnet_id                             = var.subnet_id
  ami_name                              = "orvessa-windows-server-2025-${local.version}"
  ami_description                       = "Orvessa lab base image: Windows Server 2025 Datacenter"
  ami_org_arns                          = local.share_with
  encrypt_boot                          = local.encrypt
  kms_key_id                            = var.kms_key_id
  imds_support                          = "v2.0"
  communicator                          = "ssh"
  ssh_username                          = "Administrator"
  ssh_interface                         = "session_manager"
  ssh_file_transfer_method              = "sftp"
  ssh_timeout                           = "30m"
  pause_before_ssm                      = "3m"
  temporary_security_group_source_cidrs = [var.build_cidr]
  disable_stop_instance                 = true
  user_data                             = "<powershell>\n${file("${path.root}/user-data/windows-server.ps1")}\n</powershell>"
  tags                                  = merge(local.tags, { os = "windows-server-2025" })
  run_tags                              = merge(local.tags, { Name = "packer-windows-server-2025" })

  source_ami_filter {
    owners      = ["amazon"]
    most_recent = true

    filters = {
      name                = var.windows_server_ami_name
      architecture        = "x86_64"
      virtualization-type = "hvm"
      root-device-type    = "ebs"
    }
  }

  launch_block_device_mappings {
    device_name           = "/dev/sda1"
    volume_size           = 50
    volume_type           = "gp3"
    delete_on_termination = true
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  temporary_iam_instance_profile_policy_document {
    Version = "2012-10-17"

    Statement {
      Effect   = "Allow"
      Action   = local.ssm_actions
      Resource = ["*"]
    }
  }

  dynamic "assume_role" {
    for_each = var.assume_role_arn == "" ? [] : [var.assume_role_arn]

    content {
      role_arn     = assume_role.value
      session_name = "packer-images"
    }
  }
}

source "amazon-ebs" "rhel_10" {
  region                                = var.region
  instance_type                         = "t3.small"
  subnet_id                             = var.subnet_id
  ami_name                              = "orvessa-rhel-10-${local.version}"
  ami_description                       = "Orvessa lab base image: Red Hat Enterprise Linux 10"
  ami_org_arns                          = local.share_with
  encrypt_boot                          = local.encrypt
  kms_key_id                            = var.kms_key_id
  imds_support                          = "v2.0"
  communicator                          = "ssh"
  ssh_username                          = "ec2-user"
  ssh_interface                         = "session_manager"
  ssh_timeout                           = "20m"
  pause_before_ssm                      = "90s"
  temporary_security_group_source_cidrs = [var.build_cidr]
  user_data_file                        = "${path.root}/user-data/rhel.sh"
  tags                                  = merge(local.tags, { os = "rhel-10" })
  run_tags                              = merge(local.tags, { Name = "packer-rhel-10" })

  source_ami_filter {
    owners      = ["309956199498"]
    most_recent = true

    filters = {
      name                = var.rhel_ami_name
      architecture        = "x86_64"
      virtualization-type = "hvm"
      root-device-type    = "ebs"
    }
  }

  launch_block_device_mappings {
    device_name           = "/dev/sda1"
    volume_size           = 20
    volume_type           = "gp3"
    delete_on_termination = true
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  temporary_iam_instance_profile_policy_document {
    Version = "2012-10-17"

    Statement {
      Effect   = "Allow"
      Action   = local.ssm_actions
      Resource = ["*"]
    }
  }

  dynamic "assume_role" {
    for_each = var.assume_role_arn == "" ? [] : [var.assume_role_arn]

    content {
      role_arn     = assume_role.value
      session_name = "packer-images"
    }
  }
}

source "amazon-ebs" "ubuntu_2604" {
  region                                = var.region
  instance_type                         = "t3.small"
  subnet_id                             = var.subnet_id
  ami_name                              = "orvessa-ubuntu-26.04-${local.version}"
  ami_description                       = "Orvessa lab base image: Ubuntu 26.04 LTS"
  ami_org_arns                          = local.share_with
  encrypt_boot                          = local.encrypt
  kms_key_id                            = var.kms_key_id
  imds_support                          = "v2.0"
  communicator                          = "ssh"
  ssh_username                          = "ubuntu"
  ssh_interface                         = "session_manager"
  ssh_timeout                           = "20m"
  pause_before_ssm                      = "60s"
  temporary_security_group_source_cidrs = [var.build_cidr]
  tags                                  = merge(local.tags, { os = "ubuntu-26.04" })
  run_tags                              = merge(local.tags, { Name = "packer-ubuntu-26.04" })

  source_ami_filter {
    owners      = ["099720109477"]
    most_recent = true

    filters = {
      name                = var.ubuntu_ami_name
      architecture        = "x86_64"
      virtualization-type = "hvm"
      root-device-type    = "ebs"
    }
  }

  launch_block_device_mappings {
    device_name           = "/dev/sda1"
    volume_size           = 20
    volume_type           = "gp3"
    delete_on_termination = true
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  temporary_iam_instance_profile_policy_document {
    Version = "2012-10-17"

    Statement {
      Effect   = "Allow"
      Action   = local.ssm_actions
      Resource = ["*"]
    }
  }

  dynamic "assume_role" {
    for_each = var.assume_role_arn == "" ? [] : [var.assume_role_arn]

    content {
      role_arn     = assume_role.value
      session_name = "packer-images"
    }
  }
}
