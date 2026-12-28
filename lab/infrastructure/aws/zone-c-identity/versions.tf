terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  backend "s3" {
    key = "aws/zone-c-identity.tfstate"
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      lab-zone    = "c"
      lab-phase   = "1"
      lab-stack   = "aws-zone-c-identity"
      lab-managed = "terraform"
    }
  }
}

provider "aws" {
  alias      = "production"
  region     = var.region
  sts_region = "us-east-1"

  assume_role {
    role_arn = local.administrator["zone-c-prod"]
  }

  default_tags {
    tags = {
      lab-zone    = "c"
      lab-phase   = "1"
      lab-stack   = "aws-zone-c-identity"
      lab-managed = "terraform"
    }
  }
}

provider "aws" {
  alias      = "staging"
  region     = var.region
  sts_region = "us-east-1"

  assume_role {
    role_arn = local.administrator["zone-c-staging"]
  }

  default_tags {
    tags = {
      lab-zone    = "c"
      lab-phase   = "1"
      lab-stack   = "aws-zone-c-identity"
      lab-managed = "terraform"
    }
  }
}

provider "aws" {
  alias      = "sandbox"
  region     = var.region
  sts_region = "us-east-1"

  assume_role {
    role_arn = local.administrator["sandbox"]
  }

  default_tags {
    tags = {
      lab-zone    = "c"
      lab-phase   = "1"
      lab-stack   = "aws-zone-c-identity"
      lab-managed = "terraform"
    }
  }
}

provider "aws" {
  alias      = "security"
  region     = var.region
  sts_region = "us-east-1"

  assume_role {
    role_arn = local.administrator["security"]
  }

  default_tags {
    tags = {
      lab-zone    = "c"
      lab-phase   = "1"
      lab-stack   = "aws-zone-c-identity"
      lab-managed = "terraform"
    }
  }
}
