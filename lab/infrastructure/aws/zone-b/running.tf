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

data "aws_ami" "sendera" {
  owners      = [var.image_account_id]
  most_recent = true

  filter {
    name   = "name"
    values = [var.sendera_image]
  }
}

locals {
  trust_ports = { dns-tcp = [53, "tcp"], dns-udp = [53, "udp"], kerberos-tcp = [88, "tcp"], kerberos-udp = [88, "udp"], rpc = [135, "tcp"], ldap-tcp = [389, "tcp"], ldap-udp = [389, "udp"], smb = [445, "tcp"], kpasswd-tcp = [464, "tcp"], kpasswd-udp = [464, "udp"], ldaps = [636, "tcp"], gc = [3268, "tcp"], gcs = [3269, "tcp"] }
  site_ports  = merge(local.trust_ports, { ntp = [123, "udp"], adws = [9389, "tcp"] })
}

resource "aws_security_group" "egress" {
  name        = "${local.name}-egress"
  description = "Gateway instance: forwards the outbound traffic of Kuching head office and accepts nothing from outside it"
  vpc_id      = aws_vpc.this.id

  ingress {
    description = "Traffic from head office to forward"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = [local.kuching.cidr]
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
  route_table_id         = aws_route_table.site.id
  destination_cidr_block = "0.0.0.0/0"
  network_interface_id   = aws_instance.egress.primary_network_interface_id
}

resource "aws_security_group" "controller" {
  name        = "${local.name}-controller"
  description = "SDC01: directory services for head office, and the forest trust with the corp domain controllers only"
  vpc_id      = aws_vpc.this.id

  dynamic "ingress" {
    for_each = local.site_ports

    content {
      description = "Directory traffic from head office: ${ingress.key}"
      from_port   = ingress.value[0]
      to_port     = ingress.value[0]
      protocol    = ingress.value[1]
      cidr_blocks = [local.network]
    }
  }

  dynamic "ingress" {
    for_each = local.trust_ports

    content {
      description = "Forest trust from the corp domain controllers: ${ingress.key}"
      from_port   = ingress.value[0]
      to_port     = ingress.value[0]
      protocol    = ingress.value[1]
      cidr_blocks = local.corp.controllers
    }
  }

  ingress {
    description = "RPC dynamic ports from head office and the corp domain controllers"
    from_port   = 49152
    to_port     = 65535
    protocol    = "tcp"
    cidr_blocks = concat([local.network], local.corp.controllers)
  }

  egress {
    description = "Directory traffic inside head office"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = [local.network]
  }

  dynamic "egress" {
    for_each = local.trust_ports

    content {
      description = "Forest trust to the corp domain controllers: ${egress.key}"
      from_port   = egress.value[0]
      to_port     = egress.value[0]
      protocol    = egress.value[1]
      cidr_blocks = local.corp.controllers
    }
  }

  egress {
    description = "RPC dynamic ports to the corp domain controllers"
    from_port   = 49152
    to_port     = 65535
    protocol    = "tcp"
    cidr_blocks = local.corp.controllers
  }

  dynamic "egress" {
    for_each = { https = [443, "tcp"], http = [80, "tcp"], ntp = [123, "udp"] }

    content {
      description = "Session Manager and time: ${egress.key}"
      from_port   = egress.value[0]
      to_port     = egress.value[0]
      protocol    = egress.value[1]
      cidr_blocks = ["0.0.0.0/0"]
    }
  }
}

resource "random_password" "session" {
  for_each = toset(["forest", "trust", "local-administrator", "probe"])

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

resource "aws_secretsmanager_secret" "session" {
  for_each = {
    forest              = "Password of sendera.local's built-in administrator and its Directory Services Restore Mode, made for this session"
    trust               = "Password both forests give their side of the trust between sendera.local and corp.orvessa.internal, made for this session"
    local-administrator = "The one local Administrator password Sendera sets on every member machine and in a Group Policy Preferences file (SC-23, SC-24), made for this session"
    probe               = "Password of the unprivileged trust-probe account each forest holds only while the build proves Kerberos across the trust, made for this session"
  }

  name                    = "${local.name}/${each.key}"
  description             = each.value
  recovery_window_in_days = 0
  tags                    = local.hourly
}

resource "aws_secretsmanager_secret_version" "session" {
  for_each = aws_secretsmanager_secret.session

  secret_id     = each.value.id
  secret_string = random_password.session[each.key].result
}

resource "aws_iam_role" "servers" {
  name               = "${local.name}-servers"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

resource "aws_iam_role_policy_attachment" "servers" {
  role       = aws_iam_role.servers.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "servers" {
  name = "${local.name}-servers"
  role = aws_iam_role.servers.name
}

resource "aws_instance" "sdc01" {
  ami                    = data.aws_ami.sendera.id
  instance_type          = "t3.medium"
  subnet_id              = aws_subnet.kuching.id
  private_ip             = local.kuching.controller
  vpc_security_group_ids = [aws_security_group.controller.id]
  iam_instance_profile   = aws_iam_instance_profile.servers.name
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

  tags = merge(local.hourly, { Name = "SDC01", Site = "kuching" })

  depends_on = [aws_route.egress, aws_route.to_corp]

  lifecycle {
    ignore_changes = [ami]

    precondition {
      condition     = data.aws_servicequotas_service_quota.vcpus.value >= 10
      error_message = "Zone B needs 10 standard vCPUs once SDC01, LMS01, RAS01, NAS01 and the gateway all run. Raise the account's quota L-1216C47A first."
    }
  }
}
