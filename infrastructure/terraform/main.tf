provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project     = var.name
      Environment = var.environment
      ManagedBy   = "terraform"
      Repository  = "aws-ecs-chatbot-service"
    }
  }
}

data "aws_caller_identity" "current" {}

locals {
  prefix    = "${var.name}-${var.environment}"
  app_port  = 8000
  s3_prefix = "uploads/"
  image     = "${module.ecr.repository_url}:${var.image_tag}"
}

module "network" {
  source = "./modules/network"

  name              = local.prefix
  region            = var.region
  vpc_cidr          = var.vpc_cidr
  app_port          = local.app_port
  alb_ingress_cidrs = var.alb_ingress_cidrs
}

module "ecr" {
  source = "./modules/ecr"

  name = local.prefix
}

module "s3" {
  source = "./modules/s3"

  name       = local.prefix
  account_id = data.aws_caller_identity.current.account_id
  region     = var.region
}

module "rds" {
  source = "./modules/rds"

  name                  = local.prefix
  private_subnet_ids    = module.network.private_subnet_ids
  security_group_id     = module.network.rds_security_group_id
  instance_class        = var.db_instance_class
  backup_retention_days = var.db_backup_retention_days
}

module "iam" {
  source = "./modules/iam"

  name          = local.prefix
  db_secret_arn = module.rds.master_secret_arn
  bucket_arn    = module.s3.bucket_arn
  s3_prefix     = local.s3_prefix
}

module "alb" {
  source = "./modules/alb"

  name              = local.prefix
  vpc_id            = module.network.vpc_id
  public_subnet_ids = module.network.public_subnet_ids
  security_group_id = module.network.alb_security_group_id
  app_port          = local.app_port
}

module "ecs" {
  source = "./modules/ecs"

  name               = local.prefix
  region             = var.region
  image              = local.image
  app_port           = local.app_port
  public_subnet_ids  = module.network.public_subnet_ids
  security_group_id  = module.network.ecs_security_group_id
  target_group_arn   = module.alb.target_group_arn
  execution_role_arn = module.iam.execution_role_arn
  task_role_arn      = module.iam.task_role_arn
  db_host            = module.rds.address
  db_port            = module.rds.port
  db_name            = module.rds.db_name
  db_secret_arn      = module.rds.master_secret_arn
  bucket_name        = module.s3.bucket_name
  s3_prefix          = local.s3_prefix
  desired_count      = var.desired_count
  min_capacity       = var.min_capacity
  max_capacity       = var.max_capacity

  # The target group must be attached to a listener before the service is created.
  depends_on = [module.alb]
}

module "github_oidc" {
  source = "./modules/github_oidc"

  name                 = local.prefix
  github_repository    = var.github_repository
  github_owner_id      = var.github_owner_id
  github_repository_id = var.github_repository_id
  account_id           = data.aws_caller_identity.current.account_id
  region               = var.region
  project_tag          = var.name
  ecr_repository_arn   = module.ecr.repository_arn
  execution_role_arn   = module.iam.execution_role_arn
  task_role_arn        = module.iam.task_role_arn
  log_group_name       = module.ecs.log_group_name
}

module "monitoring" {
  source = "./modules/monitoring"

  name                    = local.prefix
  region                  = var.region
  alert_email             = var.alert_email
  alb_arn_suffix          = module.alb.arn_suffix
  target_group_arn_suffix = module.alb.target_group_arn_suffix
  cluster_name            = module.ecs.cluster_name
  service_name            = module.ecs.service_name
  db_instance_id          = module.rds.identifier
}
