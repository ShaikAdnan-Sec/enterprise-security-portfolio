mock_provider "aws" {
  mock_data "aws_ami" {
    defaults = { id = "ami-0123456789abcdef0" }
  }

  mock_data "aws_availability_zones" {
    defaults = { names = ["ap-southeast-5a", "ap-southeast-5b", "ap-southeast-5c"] }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::444444444444:role/orvessa-monitoring-siem" }
  }
}

mock_provider "random" {}

mock_provider "tls" {}

variables {
  security_account_id = "444444444444"
  allowlist           = ["198.51.100.7/32"]
}

run "the_server_runs_only_while_switched_on_with_its_settings_out_of_its_start_up" {
  command = apply

  assert {
    condition     = aws_instance.siem.tags["lab-switch"] == "monitoring" && aws_instance.siem.root_block_device[0].tags["lab-switch"] == "monitoring"
    error_message = "The server and its disk carry the monitoring switch's tag, so its own off role removes them."
  }

  assert {
    condition     = aws_instance.siem.private_ip == "10.60.0.10" && aws_instance.siem.metadata_options[0].http_tokens == "required" && aws_instance.siem.root_block_device[0].encrypted
    error_message = "A fixed address, token-only instance metadata and an encrypted disk."
  }

  assert {
    condition     = !strcontains(local.siem_start, "PASSWORD=${random_password.siem["elastic"].result}") && strcontains(local.siem_start, "/orvessa-monitoring/sources/")
    error_message = "The start-up reads the passwords and each zone's log sources from encrypted parameters and holds none of them."
  }
}

run "only_the_analysts_reach_kibana_and_no_zone_is_wired_in_here" {
  command = apply

  assert {
    condition     = toset([for rule in aws_vpc_security_group_ingress_rule.analysts : rule.cidr_ipv4]) == toset(["198.51.100.7/32"]) && alltrue([for rule in aws_vpc_security_group_ingress_rule.analysts : rule.from_port == 443 && rule.to_port == 443])
    error_message = "Kibana on 443 from the allowlist; each zone adds the shippers it peers in its own stack."
  }
}

run "its_certificate_comes_from_its_own_authority" {
  command = apply

  assert {
    condition     = tls_self_signed_cert.authority.is_ca_certificate && contains(tls_self_signed_cert.authority.allowed_uses, "cert_signing")
    error_message = "The platform has an authority of its own, independent of any zone."
  }

  assert {
    condition     = toset(tls_cert_request.siem.dns_names) == toset(["siem.orvessa.example", "kibana.orvessa.example"])
    error_message = "The certificate names the addresses every shipper verifies."
  }

  assert {
    condition     = alltrue([for parameter in aws_ssm_parameter.siem : parameter.type == "SecureString" && startswith(parameter.name, "/orvessa-monitoring/")])
    error_message = "Every setting is an encrypted parameter under /orvessa-monitoring/."
  }
}

run "one_server_of_the_approved_size_that_fits_its_start_up" {
  command = apply

  assert {
    condition     = aws_instance.siem.instance_type == "t3.xlarge" && aws_instance.siem.root_block_device[0].volume_size == 100
    error_message = "One t3.xlarge with 100 GB was approved."
  }

  assert {
    condition     = length(aws_instance.siem.user_data_base64) < 16384
    error_message = "EC2 accepts at most 16 KB of start-up instructions."
  }
}

run "the_server_starts_from_an_ubuntu_image_a_week_old_at_least" {
  command = plan

  assert {
    condition     = alltrue([for day in range(0, 7) : !anytrue([for image in one(data.aws_ami.ubuntu.filter).values : strcontains(image, "-server-${formatdate("YYYYMMDD", timeadd(plantimestamp(), "-${24 * day}h"))}")])])
    error_message = "The monitoring server must not start from an Ubuntu image published in the last seven days."
  }

  assert {
    condition     = contains(one(data.aws_ami.ubuntu.filter).values, "ubuntu/images/hvm-ssd-gp3/ubuntu-*-26.04-amd64-server-${formatdate("YYYYMMDD", timeadd(plantimestamp(), "-168h"))}*") && length(one(data.aws_ami.ubuntu.filter).values) == 57
    error_message = "The monitoring server takes the newest Ubuntu image from seven days to nine weeks old."
  }
}
