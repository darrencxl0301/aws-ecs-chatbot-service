variable "name" {
  type = string
}

variable "github_repository" {
  description = "GitHub repository allowed to assume the role, as owner/name"
  type        = string
}

variable "github_owner_id" {
  description = "Numeric GitHub ID of the repository owner. GitHub puts it in the OIDC subject, see the trust policy"
  type        = string
  default     = ""
}

variable "github_repository_id" {
  description = "Numeric GitHub ID of the repository. Together with the owner ID it makes the trust rename-proof"
  type        = string
  default     = ""
}

variable "branch" {
  description = "Only workflows running on this branch can assume the role"
  type        = string
  default     = "main"
}

variable "account_id" {
  type = string
}

variable "region" {
  type = string
}

variable "project_tag" {
  description = "Value of the Project tag on the security groups the pipeline may edit"
  type        = string
}

variable "ecr_repository_arn" {
  type = string
}

variable "execution_role_arn" {
  type = string
}

variable "task_role_arn" {
  type = string
}

variable "log_group_name" {
  type = string
}

locals {
  github_owner = split("/", var.github_repository)[0]
  github_repo  = split("/", var.github_repository)[1]

  # GitHub's OIDC subject for this repository carries numeric IDs next to the names:
  #   repo:<owner>@<owner-id>/<repo>@<repo-id>:ref:refs/heads/<branch>
  # Repositories that have not adopted that format still use the plain-name form.
  # Pinning the IDs means a renamed or re-created repository cannot assume the role.
  oidc_subject = (
    var.github_owner_id != "" && var.github_repository_id != ""
    ? "repo:${local.github_owner}@${var.github_owner_id}/${local.github_repo}@${var.github_repository_id}:ref:refs/heads/${var.branch}"
    : "repo:${var.github_repository}:ref:refs/heads/${var.branch}"
  )

  cluster_arn  = "arn:aws:ecs:${var.region}:${var.account_id}:cluster/${var.name}"
  service_arn  = "arn:aws:ecs:${var.region}:${var.account_id}:service/${var.name}/app"
  task_arn     = "arn:aws:ecs:${var.region}:${var.account_id}:task/${var.name}/*"
  td_arn_start = "arn:aws:ecs:${var.region}:${var.account_id}:task-definition"
}

# GitHub's OIDC identity provider. Workflows exchange a short-lived token for temporary
# AWS credentials, so no access key is stored anywhere. One provider per account.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # Exactly one repository and one branch. A fork or another branch cannot assume the role.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [local.oidc_subject]
    }
  }
}

resource "aws_iam_role" "deploy" {
  name                 = "${var.name}-github-deploy"
  assume_role_policy   = data.aws_iam_policy_document.trust.json
  max_session_duration = 3600
}

# Least privilege for "build, push, migrate, deploy, smoke test" and nothing else.
# Infrastructure changes stay with Terraform, run by a person.
data "aws_iam_policy_document" "deploy" {
  statement {
    sid       = "EcrLogin"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid = "EcrPush"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:CompleteLayerUpload",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart",
    ]
    resources = [var.ecr_repository_arn]
  }

  # These two actions do not support resource-level permissions.
  statement {
    sid       = "TaskDefinitions"
    actions   = ["ecs:DescribeTaskDefinition", "ecs:RegisterTaskDefinition"]
    resources = ["*"]
  }

  statement {
    sid       = "UpdateService"
    actions   = ["ecs:DescribeServices", "ecs:UpdateService"]
    resources = [local.service_arn]
  }

  statement {
    sid       = "RunMigrationTask"
    actions   = ["ecs:RunTask"]
    resources = ["${local.td_arn_start}/${var.name}-migrate:*"]

    condition {
      test     = "ArnEquals"
      variable = "ecs:cluster"
      values   = [local.cluster_arn]
    }
  }

  statement {
    sid       = "InspectTasks"
    actions   = ["ecs:DescribeTasks", "ecs:StopTask"]
    resources = [local.task_arn]
  }

  statement {
    sid       = "PassOnlyTheTwoTaskRoles"
    actions   = ["iam:PassRole"]
    resources = [var.execution_role_arn, var.task_role_arn]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ecs-tasks.amazonaws.com"]
    }
  }

  statement {
    sid       = "ReadMigrationLog"
    actions   = ["logs:GetLogEvents"]
    resources = ["arn:aws:logs:${var.region}:${var.account_id}:log-group:${var.log_group_name}:log-stream:*"]
  }

  statement {
    sid       = "LookupLoadBalancer"
    actions   = ["elasticloadbalancing:DescribeLoadBalancers", "elasticloadbalancing:DescribeTargetGroups", "elasticloadbalancing:DescribeTargetHealth"]
    resources = ["*"]
  }

  # The smoke test runs from a GitHub-hosted runner, whose address is not in the ALB allow-list.
  # The workflow adds the runner's /32 for the test and removes it afterwards.
  statement {
    sid       = "TemporarilyAllowRunnerOnLoadBalancer"
    actions   = ["ec2:AuthorizeSecurityGroupIngress", "ec2:RevokeSecurityGroupIngress"]
    resources = ["arn:aws:ec2:${var.region}:${var.account_id}:security-group/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = [var.project_tag]
    }
  }
}

resource "aws_iam_role_policy" "deploy" {
  name   = "deploy-pipeline"
  role   = aws_iam_role.deploy.id
  policy = data.aws_iam_policy_document.deploy.json
}

output "role_arn" {
  description = "Put this in the GitHub repository variable AWS_ROLE_ARN"
  value       = aws_iam_role.deploy.arn
}
