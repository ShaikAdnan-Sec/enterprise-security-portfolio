terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  backend "s3" {
    key = "aws/organization.tfstate"
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      lab-zone    = "shared"
      lab-phase   = "1"
      lab-stack   = "aws-organization"
      lab-managed = "terraform"
    }
  }
}
