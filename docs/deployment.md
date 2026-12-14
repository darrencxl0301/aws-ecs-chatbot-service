# Deploying to AWS

This guide builds the whole environment with Terraform, deploys the application, checks it, and tears everything down again. Plan for one session of one to two hours. **Resources bill by the hour while they exist, so destroy them at the end of every session.**

Region: `ap-southeast-2` (Sydney) by default. Architecture: [architecture.md](architecture.md).

> **Use your account's home region.** An account created through the new AWS sign-up lives in a managed organization with a service control policy that only allows one home region, chosen from the contact country (Malaysia and most of Asia Pacific: Sydney). Creating a resource anywhere else fails with `explicit deny in a service control policy`, even for an administrator. Find the region in [AWS Settings](https://settings.aws.com) → Project → Additional info, and set `region` in `terraform.tfvars` and `AWS_DEFAULT_REGION` to it.

## What gets created

| Module | Resources |
|---|---|
| `network` | VPC, 2 public and 2 private subnets in 2 AZs, internet gateway, S3 gateway endpoint, three security groups (ALB → ECS → RDS). No NAT Gateway |
| `ecr` | Image repository with scan-on-push and a lifecycle policy |
| `s3` | Private, encrypted, versioned uploads bucket with a TLS-only policy |
| `rds` | PostgreSQL 16 on `db.t4g.micro`, private subnets, encrypted, TLS enforced, 7-day backups, master password managed by RDS in Secrets Manager |
| `iam` | ECS execution role (pull image, write logs, read the database secret) and task role (the `uploads/` prefix of one bucket) |
| `alb` | Application Load Balancer (HTTP), target group with a `/healthz` health check |
| `ecs` | Cluster, app service on Fargate with deployment circuit breaker and CPU target-tracking autoscaling (1 to 3 tasks), one-off migration task definition, log group |
| `monitoring` | SNS topic, 6 CloudWatch alarms, one dashboard |

## Prerequisites

1. An AWS account with a **budget alert already set** (Billing and Cost Management → Budgets, for example USD 10 with an email).
2. A terminal with Docker, the AWS CLI v2 and Terraform 1.6 or newer. GitHub Codespaces has Docker. If `terraform` is missing:

   ```bash
   wget -O- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp.gpg
   echo "deb [signed-by=/usr/share/keyrings/hashicorp.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
   sudo apt-get update && sudo apt-get install -y terraform
   ```

3. **Temporary credentials**, entered in the terminal only. Never write them to a file and never commit them:
   - In the IAM console create a user for this session, attach the policy needed to create the resources above (for a throwaway personal account, `AdministratorAccess`), and create an access key.
   - In the terminal:

     ```bash
     export AWS_ACCESS_KEY_ID=...
     export AWS_SECRET_ACCESS_KEY=...
     export AWS_DEFAULT_REGION=ap-southeast-2
     aws sts get-caller-identity
     ```

   - When the session is over, delete the access key and the user. The CI/CD pipeline (M4) uses GitHub OIDC with a scoped role instead of any stored key.
   - Never use root-user access keys.

## Steps

All commands run from the repository root.

**1. Configure**

```bash
cp infrastructure/terraform/terraform.tfvars.example infrastructure/terraform/terraform.tfvars
```

Edit `terraform.tfvars` (it is git-ignored): set `alert_email`, and set `alb_ingress_cidrs` to your own address (`curl -s https://checkip.amazonaws.com`, then add `/32`) so the demo is not open to the internet.

**2. Initialise and create the registry first.** The service needs an image to start, so the repository has to exist before the rest.

```bash
terraform -chdir=infrastructure/terraform init
terraform -chdir=infrastructure/terraform apply -target=module.ecr
```

**3. Build and push the image**

```bash
scripts/build_and_push.sh
```

The script prints the tag it pushed. Put it in `terraform.tfvars` as `image_tag = "<tag>"`.

**4. Review and apply everything**

```bash
terraform -chdir=infrastructure/terraform plan
terraform -chdir=infrastructure/terraform apply
```

Read the plan before typing `yes`. The RDS instance takes the longest, usually 5 to 10 minutes. Confirm the alert-email subscription from the inbox.

**5. Apply the database migrations.** The service starts before the schema exists. `/healthz` already passes (it does not use the database) but `/readyz` reports not ready until this step is done.

```bash
scripts/run_migration.sh
```

**6. Smoke test**

```bash
scripts/smoke_test.sh
```

It calls `/healthz`, `/readyz` and `POST /chat` through the load balancer.

**7. Capture evidence** (see [evidence/README.md](evidence/README.md) for the masking rules): the smoke test output, ECS service with running tasks, target group with healthy targets, the RDS instance (private, not publicly accessible), the security group rules, the CloudWatch dashboard. Hide the account ID, the email and any access key before committing a screenshot.

**8. Tear down. Do not skip this.**

```bash
terraform -chdir=infrastructure/terraform destroy
```

Then check in the console that nothing is left: EC2 → Load Balancers, RDS → Databases and Snapshots, ECS → Clusters, ECR, S3, CloudWatch → Log groups. Finally delete the temporary IAM access key and user. Look at Billing the next day to confirm the charges stopped.

## Releasing a new version

### Through GitHub Actions (OIDC, no stored keys)

`terraform apply` also creates an IAM role (`chat-dev-github-deploy`) that only the `main` branch of this repository can assume through GitHub's OIDC identity provider. [`deploy.yml`](../.github/workflows/deploy.yml) uses it to build and push the image, run the migration, roll the service over, check the targets and smoke test the ALB.

Set these once in GitHub → Settings → Secrets and variables → Actions → **Variables** (they are not secrets):

| Variable | Value |
|---|---|
| `AWS_REGION` | the region you deployed to, for example `ap-southeast-2` |
| `AWS_ROLE_ARN` | `terraform -chdir=infrastructure/terraform output -raw github_deploy_role_arn` |
| `DEPLOY_ENABLED` | `true` while the environment exists, anything else (or unset) when it is destroyed |

Then push to `main`, or start the **Deploy** workflow from the Actions tab. With `DEPLOY_ENABLED` not `true` the job is skipped, so the pipeline does not turn red while nothing is deployed. The role ARN is stable across destroy and apply (the name is fixed), so the variables only need setting once; flip `DEPLOY_ENABLED` each session.

The smoke test runs from a GitHub-hosted runner, which is not in `alb_ingress_cidrs`. The workflow adds the runner's own address to the ALB security group for the test and removes it in a final step that always runs. The deploy role may only edit security groups tagged with this project.

### From a terminal (same script)

```bash
scripts/build_and_push.sh                      # prints the tag it pushed
IMAGE=<registry>/chat-dev:<tag> scripts/deploy_release.sh
```

`deploy_release.sh` registers new task definition revisions with the image, runs the migration as a one-off task, updates the service, waits until it is stable, and checks that every target is healthy. The service ignores task-definition changes in Terraform, so a later `terraform apply` does not undo a release.

ECS replaces tasks gradually (minimum healthy 100 percent). If the new tasks never become healthy, the deployment circuit breaker rolls the service back and the script exits with an error. Migrations must stay backward compatible with the previous version, because a rollback does not undo the schema.

## Autoscaling and rollback demonstrations (M5)

Both are done against the live environment, then captured with a screenshot.

**Autoscaling.** The service scales between 1 and 3 tasks to keep average CPU near 50 percent. Generate load for ten minutes and watch the task count:

```bash
python3 scripts/load_test.py --url http://$(terraform -chdir=infrastructure/terraform output -raw alb_dns_name) --duration 600 --concurrency 40
```

It prints a progress line every 10 seconds, including `tasks running/desired`. Capture the ECS service (tasks going from 1 to more), the CloudWatch dashboard (CPU and request count) and, if they fire, the alarm emails. Scale-in happens many minutes after the load stops, so it is not waited for.

**Rollback.**

```bash
scripts/demo_rollback.sh
```

It registers a deliberately broken revision (the container exits at once), rolls it out, and polls until ECS has stopped the release and returned to the last good revision. This takes roughly 5 to 10 minutes. The previous task keeps serving requests meanwhile. Capture ECS → service → Events.

## Differences from the design

[architecture.md](architecture.md) describes the target design. This is what the Terraform in this repository does today.

| Design | Current implementation |
|---|---|
| Separate migration execution role, application connects as `app_rw` without DDL rights | One execution role. The application and the migration task both use the RDS-managed master credentials. The least-privilege roles are a planned database change (M6) |
| LLM key in Secrets Manager | The deployed service runs the `mock` provider. No key is needed or stored |
| HTTPS | HTTP only. HTTPS needs a domain and an ACM certificate |
| Terraform state in a private versioned S3 bucket | Local state, git-ignored. Fine for one person and a short-lived environment |
| Deployment by GitHub Actions through OIDC | Done and evidenced ([run log](evidence/m4-deploy-pipeline.txt)). The trust policy pins the numeric owner and repository IDs that GitHub puts in the token subject |
| Custom metrics for LLM latency and errors | Standard ALB, ECS and RDS metrics only (M5) |

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `explicit deny in a service control policy` on a resource that should be allowed | The region does not match the account's home region (see the note at the top). Use the region shown in AWS Settings → Project → Additional info |
| `Could not assume role with OIDC: Not authorized to perform sts:AssumeRoleWithWebIdentity` | The role's trust policy does not match the `sub` claim GitHub sends. Newer repositories get a subject with numeric IDs (`repo:<owner>@<owner-id>/<repo>@<repo-id>:ref:refs/heads/main`), not just names. The Terraform pins those IDs (`github_owner_id`, `github_repository_id`). Print the real claims with the debug step in `deploy.yml` and compare |
| Tasks stop with `CannotPullContainerError` | The image tag in `terraform.tfvars` was not pushed to ECR, or the tag is misspelled |
| ALB returns 503 | No healthy target yet. Wait a minute, then look at ECS → service → Events and the log group `/ecs/chat-dev` |
| `/healthz` is fine but `/readyz` fails | Migrations were not run (step 5), or the task cannot reach the database. Check the security group chain |
| `destroy` hangs on a security group or subnet | A network interface of a stopping task is still attached. Wait a few minutes and run `destroy` again |
| A resource already exists after an interrupted run | Import it, or delete it in the console and apply again |

## Cost

The load balancer, the Fargate task, the RDS instance with its storage and every public IPv4 address bill per hour while they exist. Nothing here uses a NAT Gateway, which is the usual hidden cost. Check the current prices for your region (`ap-southeast-2` by default) in the [AWS Pricing Calculator](https://calculator.aws/) before the first apply; real figures from Cost Explorer will be added to the README after the first deployment.
