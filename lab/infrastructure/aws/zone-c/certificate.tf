locals {
  hosts = [for name in ["api", "merchants", "business", "login", "backoffice"] : "${name}.orvessapay.example"]
}

resource "tls_private_key" "certificate" {
  for_each = toset(["authority", "gateway", "siem"])

  algorithm   = "ECDSA"
  ecdsa_curve = "P256"
}

resource "tls_self_signed_cert" "authority" {
  private_key_pem       = tls_private_key.certificate["authority"].private_key_pem
  is_ca_certificate     = true
  set_subject_key_id    = true
  set_authority_key_id  = true
  validity_period_hours = 24 * 365 * 5
  allowed_uses          = ["cert_signing", "crl_signing"]

  subject {
    common_name  = "OrvessaPay lab authority"
    organization = "Orvessa Financial Group (synthetic)"
  }
}

resource "tls_cert_request" "gateway" {
  private_key_pem = tls_private_key.certificate["gateway"].private_key_pem
  dns_names       = local.hosts

  subject {
    common_name = local.hosts[0]
  }
}

resource "tls_locally_signed_cert" "gateway" {
  cert_request_pem      = tls_cert_request.gateway.cert_request_pem
  ca_private_key_pem    = tls_private_key.certificate["authority"].private_key_pem
  ca_cert_pem           = tls_self_signed_cert.authority.cert_pem
  validity_period_hours = 24 * 90
  early_renewal_hours   = 24 * 30
  set_subject_key_id    = true
  allowed_uses          = ["digital_signature", "server_auth"]
}

resource "aws_acm_certificate" "gateway" {
  private_key       = tls_private_key.certificate["gateway"].private_key_pem
  certificate_body  = tls_locally_signed_cert.gateway.cert_pem
  certificate_chain = tls_self_signed_cert.authority.cert_pem

  lifecycle {
    create_before_destroy = true
  }
}
