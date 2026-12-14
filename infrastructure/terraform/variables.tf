variable "region" {
  description = "AWS region. Accounts created with the new AWS sign-up are limited to one home region (see docs/deployment.md)."
  type        = string
  default     = "ap-southeast-2"
}

variable "name" {
  description = "Project name, used as a prefix for resource names"
  type        = string
  default     = "chat"
}

variable "environment" {
  description = "Environment name"
  type        = string
  default     = "dev"
}

variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}

variable "alb_ingress_cidrs" {
  description = "CIDR blocks allowed to reach the ALB. Restrict to your own IP (x.x.x.x/32) for demos."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "image_tag" {
  description = "Tag of the image in ECR that the service and the migration task run"
  type        = string
  default     = "latest"
}

variable "desired_count" {
  description = "Initial number of tasks (autoscaling takes over afterwards)"
  type        = number
  default     = 1
}

variable "min_capacity" {
  type    = number
  default = 1
}

variable "max_capacity" {
  type    = number
  default = 3
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "db_backup_retention_days" {
  type    = number
  default = 7
}

variable "github_repository" {
  description = "GitHub repository (owner/name) whose main branch may deploy through OIDC"
  type        = string
  default     = "darrencxl0301/aws-ecs-chatbot-service"
}

variable "alert_email" {
  description = "Email for CloudWatch alarm notifications (needs confirming from the inbox). Empty disables it."
  type        = string
  default     = ""
}

variable "github_owner_id" {
  description = "Numeric GitHub ID of the repository owner (the sub claim of the OIDC token contains it). See docs/deployment.md"
  type        = string
  default     = "129241041"
}

variable "github_repository_id" {
  description = "Numeric GitHub ID of the repository (the sub claim of the OIDC token contains it)"
  type        = string
  default     = "1495016678"
}
