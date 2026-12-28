data "aws_partition" "current" {}

locals {
  name      = "orvessapay-prod"
  trail     = "orvessapay-production"
  suffix    = substr(sha256(var.production_account_id), 0, 8)
  reachable = distinct(concat(var.allowlist, var.runner))
  arn       = "arn:${data.aws_partition.current.partition}"
  hourly    = { lab-switch = "zone-c" }

  tags = {
    lab-zone    = "c"
    lab-phase   = "1"
    lab-stack   = "aws-zone-c"
    lab-managed = "terraform"
  }
}

module "archive" {
  source = "../modules/log-archive"

  providers = {
    aws = aws.security
  }

  account_id = var.production_account_id
  trail_arn  = "${local.arn}:cloudtrail:${var.region}:${var.production_account_id}:trail/${local.trail}"
  suffix     = local.suffix
}

module "platform" {
  source = "../modules/orvessapay"

  name               = local.name
  region             = var.region
  account_id         = var.production_account_id
  suffix             = local.suffix
  domain             = "orvessapay.example"
  network            = "10.50.0.0/16"
  trail              = local.trail
  log_bucket         = module.archive.bucket
  reachable          = local.reachable
  kubernetes_version = var.kubernetes_version
  nodes              = { type = "t3.large", count = 2 }
  database_class     = "db.t4g.micro"
  firewall           = true
  switch             = local.hourly["lab-switch"]
  tags               = local.tags
}
