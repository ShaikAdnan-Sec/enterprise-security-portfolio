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
    key = "aws/zone-b.tfstate"
  }
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.zone_b_account_id]

  assume_role {
    role_arn = "arn:aws:iam::${var.zone_b_account_id}:role/lab-zone-b-build"
  }

  default_tags {
    tags = {
      lab-zone    = "b"
      lab-phase   = "1"
      lab-stack   = "aws-zone-b"
      lab-managed = "terraform"
    }
  }
}

provider "aws" {
  alias               = "zone_a"
  region              = var.region
  allowed_account_ids = [var.zone_a_account_id]

  assume_role {
    role_arn = "arn:aws:iam::${var.zone_a_account_id}:role/lab-zone-a-sendera-link"
  }

  default_tags {
    tags = {
      lab-zone    = "b"
      lab-phase   = "1"
      lab-stack   = "aws-zone-b"
      lab-managed = "terraform"
    }
  }
}
