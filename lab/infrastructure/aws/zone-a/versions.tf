terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.7"
    }
  }

  backend "s3" {
    key = "aws/zone-a.tfstate"
  }
}

provider "aws" {
  region = var.region

  assume_role {
    role_arn = "arn:aws:iam::${var.zone_a_account_id}:role/lab-zone-a-build"
  }

  default_tags {
    tags = {
      lab-zone    = "a"
      lab-phase   = "1"
      lab-stack   = "aws-zone-a"
      lab-managed = "terraform"
    }
  }
}

provider "aws" {
  alias               = "monitoring"
  region              = var.region
  allowed_account_ids = [var.security_account_id]

  assume_role {
    role_arn = "arn:aws:iam::${var.security_account_id}:role/lab-monitoring-build"
  }

  default_tags {
    tags = {
      lab-zone    = "a"
      lab-phase   = "1"
      lab-stack   = "aws-zone-a"
      lab-managed = "terraform"
    }
  }
}
