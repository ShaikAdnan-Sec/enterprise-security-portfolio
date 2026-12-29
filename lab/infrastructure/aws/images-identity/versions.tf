terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  backend "s3" {
    key = "aws/images-identity.tfstate"
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      lab-zone    = "shared"
      lab-phase   = "1"
      lab-stack   = "aws-images-identity"
      lab-managed = "terraform"
    }
  }
}

provider "aws" {
  alias      = "shared"
  region     = var.region
  sts_region = "us-east-1"

  assume_role {
    role_arn = "arn:aws:iam::${local.account_id}:role/OrganizationAccountAccessRole"
  }

  default_tags {
    tags = {
      lab-zone    = "shared"
      lab-phase   = "1"
      lab-stack   = "aws-images-identity"
      lab-managed = "terraform"
    }
  }
}
