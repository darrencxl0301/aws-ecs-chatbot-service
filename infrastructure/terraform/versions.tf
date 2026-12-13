terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # State is local and git-ignored. A shared remote state (private, versioned S3 bucket
  # with locking) is part of the production design, not of this single-person demo.
}
