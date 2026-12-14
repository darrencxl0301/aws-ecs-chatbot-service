output "github_deploy_role_arn" {
  description = "Set as the GitHub repository variable AWS_ROLE_ARN"
  value       = module.github_oidc.role_arn
}

output "region" {
  value = var.region
}

output "alb_dns_name" {
  description = "Public address of the service (HTTP)"
  value       = module.alb.dns_name
}

output "ecr_repository_url" {
  value = module.ecr.repository_url
}

output "ecs_cluster_name" {
  value = module.ecs.cluster_name
}

output "ecs_service_name" {
  value = module.ecs.service_name
}

output "migrate_task_definition" {
  value = module.ecs.migrate_task_definition
}

output "public_subnet_ids" {
  description = "Subnets used when running the one-off migration task"
  value       = module.network.public_subnet_ids
}

output "ecs_security_group_id" {
  description = "Security group used when running the one-off migration task"
  value       = module.network.ecs_security_group_id
}

output "log_group_name" {
  value = module.ecs.log_group_name
}

output "uploads_bucket" {
  value = module.s3.bucket_name
}

output "db_endpoint" {
  value = module.rds.address
}

output "dashboard_name" {
  value = module.monitoring.dashboard_name
}
