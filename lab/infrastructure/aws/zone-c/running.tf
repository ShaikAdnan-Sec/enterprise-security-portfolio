data "aws_ami" "ubuntu" {
  provider = aws.security

  owners      = ["099720109477"]
  most_recent = true

  filter {
    name   = "name"
    values = [for day in range(7, 64) : "ubuntu/images/hvm-ssd-gp3/ubuntu-*-26.04-amd64-server-${formatdate("YYYYMMDD", timeadd(plantimestamp(), "-${24 * day}h"))}*"]
  }
}

resource "aws_instance" "siem" {
  provider = aws.security

  ami                         = data.aws_ami.ubuntu.id
  instance_type               = "t3.xlarge"
  subnet_id                   = aws_subnet.security.id
  private_ip                  = local.siem_address
  vpc_security_group_ids      = [aws_security_group.siem.id]
  iam_instance_profile        = aws_iam_instance_profile.siem.name
  associate_public_ip_address = true
  ebs_optimized               = true
  user_data_replace_on_change = true
  user_data_base64            = base64gzip(local.siem_start)

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 100
    encrypted   = true
    tags        = merge(local.tags, local.hourly)
  }

  tags = merge(local.hourly, { Name = "orvessa-monitoring-siem" })

  lifecycle {
    ignore_changes = [ami]
  }

  depends_on = [aws_ssm_parameter.siem, aws_route.security_internet, aws_iam_role_policy.siem, aws_s3_bucket_notification.logs]
}
