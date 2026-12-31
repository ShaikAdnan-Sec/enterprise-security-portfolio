terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  backend "s3" {
    key = "aws/zone-b-identity.tfstate"
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      lab-zone    = "b"
      lab-phase   = "1"
      lab-stack   = "aws-zone-b-identity"
      lab-managed = "terraform"
    }
  }
}

provider "aws" {
  alias      = "zone_b"
  region     = var.region
  sts_region = "us-east-1"

  assume_role {
    role_arn = "arn:aws:iam::${local.accounts["orvessa-zone-b-sendera"]}:role/OrganizationAccountAccessRole"
  }

  default_tags {
    tags = {
      lab-zone    = "b"
      lab-phase   = "1"
      lab-stack   = "aws-zone-b-identity"
      lab-managed = "terraform"
    }
  }
}

provider "aws" {
  alias      = "zone_a"
  region     = var.region
  sts_region = "us-east-1"

  assume_role {
    role_arn = "arn:aws:iam::${local.accounts["orvessa-zone-a-datacentre"]}:role/OrganizationAccountAccessRole"
  }

  default_tags {
    tags = {
      lab-zone    = "b"
      lab-phase   = "1"
      lab-stack   = "aws-zone-b-identity"
      lab-managed = "terraform"
    }
  }
}
