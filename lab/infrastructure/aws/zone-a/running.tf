data "aws_ami" "ubuntu" {
  owners      = ["099720109477"]
  most_recent = true

  filter {
    name   = "name"
    values = [for day in range(7, 64) : "ubuntu/images/hvm-ssd-gp3/ubuntu-*-26.04-arm64-server-${formatdate("YYYYMMDD", timeadd(plantimestamp(), "-${24 * day}h"))}*"]
  }
}

data "aws_servicequotas_service_quota" "vcpus" {
  service_code = "ec2"
  quota_code   = "L-1216C47A"
}

data "aws_ami" "windows" {
  owners      = [var.image_account_id]
  most_recent = true

  filter {
    name   = "name"
    values = ["orvessa-windows-server-2025-*"]
  }
}

resource "aws_security_group" "egress" {
  name        = "${local.name}-egress"
  description = "Gateway instance: forwards the outbound traffic of the sites and accepts nothing from outside the zone"
  vpc_id      = aws_vpc.this.id

  ingress {
    description = "Traffic from the sites to forward"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = [for site in local.sites : site.cidr]
  }

  egress {
    description = "Out to the internet"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

data "aws_iam_policy_document" "ec2_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "egress" {
  name               = "${local.name}-egress"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

resource "aws_iam_role_policy_attachment" "egress" {
  role       = aws_iam_role.egress.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "egress" {
  name = "${local.name}-egress"
  role = aws_iam_role.egress.name
}

resource "aws_instance" "egress" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = "t4g.nano"
  subnet_id                   = aws_subnet.public.id
  vpc_security_group_ids      = [aws_security_group.egress.id]
  iam_instance_profile        = aws_iam_instance_profile.egress.name
  associate_public_ip_address = true
  ebs_optimized               = true
  source_dest_check           = false
  user_data_replace_on_change = true
  user_data                   = templatefile("${path.module}/egress.yaml.tftpl", { network = local.network })

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 8
    encrypted   = true
    tags        = local.hourly
  }

  tags = merge(local.hourly, { Name = "${local.name}-egress" })

  lifecycle {
    ignore_changes = [ami]
  }
}

resource "aws_route" "egress" {
  route_table_id         = aws_route_table.sites.id
  destination_cidr_block = "0.0.0.0/0"
  network_interface_id   = aws_instance.egress.primary_network_interface_id
}

resource "aws_security_group" "controllers" {
  name        = "${local.name}-controllers"
  description = "Domain controllers: directory services for the network of the zone only"
  vpc_id      = aws_vpc.this.id

  dynamic "ingress" {
    for_each = { dns-tcp = [53, "tcp"], dns-udp = [53, "udp"], kerberos-tcp = [88, "tcp"], kerberos-udp = [88, "udp"], rpc = [135, "tcp"], ldap-tcp = [389, "tcp"], ldap-udp = [389, "udp"], smb = [445, "tcp"], kpasswd-tcp = [464, "tcp"], kpasswd-udp = [464, "udp"], ldaps = [636, "tcp"], gc = [3268, "tcp"], gcs = [3269, "tcp"], ntp = [123, "udp"], adws = [9389, "tcp"] }

    content {
      description = "Directory traffic: ${ingress.key}"
      from_port   = ingress.value[0]
      to_port     = ingress.value[0]
      protocol    = ingress.value[1]
      cidr_blocks = [local.network]
    }
  }

  ingress {
    description = "RPC dynamic ports between and to the domain controllers"
    from_port   = 49152
    to_port     = 65535
    protocol    = "tcp"
    cidr_blocks = [local.network]
  }

  dynamic "ingress" {
    for_each = local.trust_ports

    content {
      description = "Forest trust from the Sendera domain controller: ${ingress.key}"
      from_port   = ingress.value[0]
      to_port     = ingress.value[0]
      protocol    = ingress.value[1]
      cidr_blocks = [local.sendera]
    }
  }

  ingress {
    description = "RPC dynamic ports from the Sendera domain controller, for the forest trust"
    from_port   = 49152
    to_port     = 65535
    protocol    = "tcp"
    cidr_blocks = [local.sendera]
  }

  egress {
    description = "Replication and directory traffic inside the zone"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = [local.network]
  }

  dynamic "egress" {
    for_each = local.trust_ports

    content {
      description = "Forest trust to the Sendera domain controller: ${egress.key}"
      from_port   = egress.value[0]
      to_port     = egress.value[0]
      protocol    = egress.value[1]
      cidr_blocks = [local.sendera]
    }
  }

  egress {
    description = "RPC dynamic ports to the Sendera domain controller, for the forest trust"
    from_port   = 49152
    to_port     = 65535
    protocol    = "tcp"
    cidr_blocks = [local.sendera]
  }

  egress {
    description = "Logs to Elastic Security in the security account"
    from_port   = 9200
    to_port     = 9200
    protocol    = "tcp"
    cidr_blocks = ["${local.siem_address}/32"]
  }

  dynamic "egress" {
    for_each = { https = [443, "tcp"], http = [80, "tcp"], ntp = [123, "udp"] }

    content {
      description = "Updates, Session Manager and time: ${egress.key}"
      from_port   = egress.value[0]
      to_port     = egress.value[0]
      protocol    = egress.value[1]
      cidr_blocks = ["0.0.0.0/0"]
    }
  }
}

resource "random_password" "forest" {
  keepers = {
    session = plantimestamp()
  }

  length           = 32
  min_upper        = 2
  min_lower        = 2
  min_numeric      = 2
  min_special      = 2
  override_special = "!#%*+-=?@^_"
}

resource "aws_secretsmanager_secret" "forest" {
  name                    = "${local.name}/forest-administrator"
  description             = "Password of the forest's built-in administrator and its Directory Services Restore Mode, made for this session"
  recovery_window_in_days = 0
  tags                    = local.hourly
}

resource "aws_secretsmanager_secret_version" "forest" {
  secret_id     = aws_secretsmanager_secret.forest.id
  secret_string = random_password.forest.result
}

resource "aws_iam_role" "controllers" {
  name               = "${local.name}-controllers"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

resource "aws_iam_role_policy_attachment" "controllers" {
  role       = aws_iam_role.controllers.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "controllers" {
  name = "${local.name}-controllers"
  role = aws_iam_role.controllers.name
}

resource "aws_instance" "controller" {
  for_each = { dc01 = "cyberjaya", dc02 = "johor-bahru" }

  ami                    = data.aws_ami.windows.id
  instance_type          = "t3.medium"
  subnet_id              = aws_subnet.site[each.value].id
  private_ip             = local.sites[each.value].controller
  vpc_security_group_ids = [aws_security_group.controllers.id]
  iam_instance_profile   = aws_iam_instance_profile.controllers.name
  ebs_optimized          = true

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 50
    encrypted   = true
    tags        = local.hourly
  }

  tags = merge(local.hourly, { Name = upper(each.key), Site = each.value })

  depends_on = [aws_route.egress]

  lifecycle {
    precondition {
      condition     = data.aws_servicequotas_service_quota.vcpus.value >= 6
      error_message = "Zone A needs 6 standard vCPUs: two domain controllers and the gateway. Raise the account's quota L-1216C47A first."
    }
  }
}
