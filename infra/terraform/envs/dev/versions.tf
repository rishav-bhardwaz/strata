terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.70"
    }
  }

  # Configure remote state before the first real apply, e.g.:
  # backend "s3" {
  #   bucket       = "<state-bucket>"
  #   key          = "strata/dev.tfstate"
  #   region       = "ap-south-1"
  #   use_lockfile = true
  # }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = {
      project     = "strata"
      environment = "dev"
      managed_by  = "terraform"
    }
  }
}
