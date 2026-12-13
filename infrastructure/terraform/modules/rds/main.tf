variable "name" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "security_group_id" {
  type = string
}

variable "db_name" {
  type    = string
  default = "chat"
}

variable "master_username" {
  type    = string
  default = "chat_admin"
}

variable "instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "allocated_storage" {
  description = "Storage in GiB (gp3 requires at least 20 for PostgreSQL)"
  type        = number
  default     = 20
}

variable "backup_retention_days" {
  description = "Automated backup retention; also the point-in-time recovery window"
  type        = number
  default     = 7
}

variable "multi_az" {
  type    = bool
  default = false
}

resource "aws_db_subnet_group" "this" {
  name       = "${var.name}-db"
  subnet_ids = var.private_subnet_ids
}

resource "aws_db_parameter_group" "this" {
  name        = "${var.name}-pg16"
  family      = "postgres16"
  description = "PostgreSQL 16: TLS enforced, slow query logging"

  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }

  # Log statements slower than 500 ms. They appear in the RDS log files in the console. Exporting
  # them to CloudWatch Logs is left off so `terraform destroy` leaves no orphaned log group behind.
  parameter {
    name  = "log_min_duration_statement"
    value = "500"
  }
}

resource "aws_db_instance" "this" {
  identifier = "${var.name}-db"

  engine         = "postgres"
  engine_version = "16"
  instance_class = var.instance_class

  allocated_storage = var.allocated_storage
  storage_type      = "gp3"
  storage_encrypted = true

  db_name  = var.db_name
  username = var.master_username
  # RDS creates and rotates the master password in Secrets Manager.
  # It never appears in Terraform state or in this repository.
  manage_master_user_password = true

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [var.security_group_id]
  parameter_group_name   = aws_db_parameter_group.this.name
  publicly_accessible    = false
  multi_az               = var.multi_az

  backup_retention_period    = var.backup_retention_days
  copy_tags_to_snapshot      = true
  auto_minor_version_upgrade = true

  # Demo environment: destroy must not be blocked. A real environment would
  # set deletion_protection = true and keep a final snapshot.
  deletion_protection = false
  skip_final_snapshot = true
  apply_immediately   = true
}

output "address" {
  value = aws_db_instance.this.address
}

output "port" {
  value = aws_db_instance.this.port
}

output "db_name" {
  value = aws_db_instance.this.db_name
}

output "identifier" {
  value = aws_db_instance.this.identifier
}

output "master_secret_arn" {
  description = "Secrets Manager secret managed by RDS (JSON with username and password)"
  value       = aws_db_instance.this.master_user_secret[0].secret_arn
}
