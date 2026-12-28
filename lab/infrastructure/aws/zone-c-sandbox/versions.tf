terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  backend "s3" {
    key = "aws/zone-c-sandbox.tfstate"
  }
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.sandbox_account_id]

  assume_role {
    role_arn = "arn:aws:iam::${var.sandbox_account_id}:role/lab-zone-c-sandbox-build"
  }

  default_tags {
    tags = local.tags
  }
}

provider "aws" {
  alias               = "security"
  region              = var.region
  allowed_account_ids = [var.security_account_id]

  assume_role {
    role_arn = "arn:aws:iam::${var.security_account_id}:role/lab-zone-c-sandbox-build"
  }

  default_tags {
    tags = local.tags
  }
}
