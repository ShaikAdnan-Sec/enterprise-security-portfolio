terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }

    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }

    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }

  backend "s3" {
    key = "aws/monitoring.tfstate"
  }
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.security_account_id]

  assume_role {
    role_arn = "arn:aws:iam::${var.security_account_id}:role/lab-monitoring-build"
  }

  default_tags {
    tags = local.tags
  }
}
