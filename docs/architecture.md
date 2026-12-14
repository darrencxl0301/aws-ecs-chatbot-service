# Architecture

> Design document. Nothing here is claimed as implemented until it is marked ✅ in the README status table with evidence.

## 0. Scope

The application is **deliberately minimal**: a small FastAPI chat service that stores conversations in PostgreSQL and accepts file uploads. The point of the project is everything around it: packaging, networking, identity, delivery, monitoring, recovery and cost control on AWS.

- **No retrieval or ML features are built here.** Machine-learning work lives in my other repositories.
- **LLM access goes through a provider interface** with two implementations: `mock` (deterministic, free, used by default in CI, local runs and load tests) and `openai` (used for demos, key from Secrets Manager).

## 1. Overview

```mermaid
flowchart LR
    User(["User / browser / curl"]) -->|"HTTP(S)"| ALB["Application Load Balancer"]

    subgraph VPC["VPC, 2 Availability Zones"]
        ALB --> SVC["ECS Fargate service<br/>FastAPI container"]
        SVC -->|"SQL, SG-restricted"| RDS[("RDS PostgreSQL<br/>private subnets")]
    end

    SVC -->|"uploaded files"| S3[("S3")]
    SVC -->|"chat completions"| LLM{{"OpenAI API<br/>or mock provider"}}
    SM["Secrets Manager"] -.->|"injected at task start"| SVC
    SVC -->|"logs + custom metrics"| CW["CloudWatch"]
    RDS -->|"metrics + Performance Insights"| CW
    CW -->|"alarms"| SNS["SNS email"]

    GH["GitHub Actions"] -->|"OIDC role: push image"| ECR["ECR"]
    GH -->|"migrate, then update service"| SVC
    ECR -.->|"image pull"| SVC
```

## 2. API and data flows

| Endpoint | Purpose |
|---|---|
| `GET /healthz` | Liveness; used by the ALB |
| `GET /readyz` | Readiness; checks the database; used by the post-deploy smoke test |
| `POST /chat` | Send a message in a session and get a reply |
| `GET /sessions/{id}/messages` | Read conversation history |
| `POST /files`, `GET /files` | Upload a file to S3 and list uploaded files |

**Chat request**
1. Browser or client sends `POST /chat` through the ALB.
2. The service loads recent messages for the session from PostgreSQL and calls the configured provider with a timeout.
3. User and assistant messages are stored with token counts, and the reply is returned.

**File upload**
1. `POST /files` writes the object to S3 under `uploads/` using the task role (no stored keys) and records metadata in the database.

## 3. Data model (PostgreSQL)

```text
sessions(id, created_at)
messages(id, session_id → sessions, role, content, tokens_in, tokens_out, created_at)
files(id, filename, storage_key, size_bytes, created_at)
```

- Indexes: composite B-tree on `messages(session_id, created_at)`.
- Schema changes go through versioned migrations (Alembic) run by the pipeline, never by hand.

## 4. Components

| Component | Role | Notes |
|---|---|---|
| ECS Fargate service | Runs the FastAPI container | 1 to 3 tasks, rolling deployment |
| ALB | Public entry point and health-based routing | Health check on `/healthz` |
| ECR | Image registry | Scan on push, lifecycle policy keeps recent images |
| RDS PostgreSQL | Conversations and file metadata | Private subnets, encrypted, automated backups. Details in [dba-runbook.md](dba-runbook.md) |
| S3 | Uploaded files | Private, encrypted, public access blocked, versioning on |
| Secrets Manager | LLM API key, app database credentials, RDS-managed master secret | Injected through task definitions |
| CloudWatch | Logs, metrics, dashboard, alarms | Custom metrics emitted as structured logs |
| SNS | Alarm notification | Email subscription |

## 5. Network

- One VPC across two Availability Zones.
  - **Public subnets:** ALB and Fargate tasks. Tasks get a public IP so they can reach ECR, Secrets Manager and the LLM API without a NAT Gateway. Their security group only accepts traffic from the ALB.
  - **Private subnets:** the RDS instance (DB subnet group spans both AZs). No public accessibility and no route to an internet gateway.
- Security group chain: `ALB-SG → ECS-SG (app port)` and `ECS-SG → RDS-SG (5432)`. Nothing else is allowed in.
- An S3 gateway endpoint keeps S3 traffic off the internet at no charge.
- The production variant would move tasks to private subnets with NAT or VPC endpoints for ECR, Secrets Manager, CloudWatch and S3. The current layout is a deliberate cost trade-off, not an oversight.
- HTTPS needs a domain and an ACM certificate. Until a domain exists the ALB serves HTTP and HTTPS stays "designed, not implemented".

## 6. Security

**Principle:** no long-lived credentials; each identity gets only what it needs.

| Identity | Purpose | Permissions (scoped to specific resources) |
|---|---|---|
| GitHub deploy role (OIDC) | Assumed by Actions | Push to one ECR repo, register task definitions, run the migration task, update one ECS service, `iam:PassRole` for the task roles only. Trust policy restricted to this repository and the `main` branch |
| Service execution role | Used by ECS to start the app task | Pull from ECR, write logs, read the LLM key secret and the app database secret only |
| Service task role | Used by the application code | Read/write the `uploads/` prefix of one S3 bucket |
| Migration execution role | Used by the one-off migration task | Pull from ECR, write logs, read the RDS-managed master secret. The running service cannot read it |

Database
- Three database roles: an admin (RDS-managed master, used only by migrations), `app_rw` (DML on application tables, no DDL) and `readonly`. See the runbook for the privilege matrix.
- Encrypted at rest, TLS enforced with `rds.force_ssl`, not publicly accessible, master password managed by RDS in Secrets Manager so it never appears in Terraform state or the repository.

Other controls
- The LLM key lives only in Secrets Manager and has a spend limit set on the provider side. `.env` is git-ignored and secret scanning with push protection is enabled on the repository.
- S3: block public access, default encryption, bucket policy denying non-TLS requests.
- Container runs as a non-root user; image scanned on push.
- Terraform state in a private, versioned S3 bucket with locking enabled (design; the demo environment uses local, git-ignored state).
- End-user authentication is out of scope for v1. Future option: Cognito in front of the ALB.

## 7. CI/CD

**Pull request (`ci.yml`)**: lint, unit tests against a real PostgreSQL (service container) using the mock provider, Docker build, `terraform fmt`, `validate` and `plan` (plan output posted to the PR).

**Push to `main` (`deploy.yml`)**
1. Assume the deploy role through OIDC.
2. Build the image, tag with the git SHA, push to ECR.
3. Run database migrations as a one-off ECS task and wait for it. A non-zero exit stops the pipeline before any traffic is affected.
4. Register a new task definition revision with the new image and update the service.
5. Wait for service stability. If new tasks fail health checks, the deployment circuit breaker rolls back automatically.
6. Smoke test `/readyz` through the ALB; fail the workflow if the app cannot reach its database.

Implementation note: `ci.yml` runs `terraform fmt`, `init` and `validate` plus shellcheck and actionlint. It does not run `terraform plan`, which would need AWS credentials in pull requests. `terraform apply` is run by a person from a terminal, not by a workflow.

Migration rule: schema changes must be backward compatible with the previous app version (add first, remove later), because an application rollback does not roll back the schema.

Infrastructure changes (`terraform apply`) are a manual `workflow_dispatch` with an approval step, so a merge cannot silently change networking or IAM.

## 8. Observability

| Signal | Source | Purpose |
|---|---|---|
| Application logs | `awslogs` driver to CloudWatch Logs, JSON format with request id | Debugging, audit |
| CPU and memory | ECS service metrics | Capacity and autoscaling |
| Request count, 5xx, p95 latency | ALB metrics | User-facing health |
| LLM latency, LLM errors, tokens in/out | Custom metrics via CloudWatch Embedded Metric Format (structured log lines, no extra IAM) | Dependency health and cost |
| RDS CPU, FreeableMemory, FreeStorageSpace, DatabaseConnections, Read/Write latency | RDS metrics | Database health |
| Top SQL and wait events | RDS Performance Insights, `pg_stat_statements` | Query-level diagnosis |

Alarms (initial thresholds, to be tuned from real traffic): ALB 5xx rate, p95 target response time, unhealthy host count, ECS CPU, LLM error count, RDS CPU, low free storage, high connection count. All notify through SNS email. One dashboard shows application, ALB and database panels together.

## 9. Reliability

- **Health checks:** `/healthz` is liveness only (the process can serve requests) and is what the ALB uses. It deliberately does not touch the database, so a database outage does not make ECS kill healthy tasks and turn a partial failure into a full one. `/readyz` checks the database and is used by the post-deploy smoke test and the dashboard.
- **Rollback:** ECS deployment circuit breaker with rollback enabled; a bad release is demonstrated deliberately and captured as evidence.
- **Timeouts and retries:** LLM calls have a hard timeout; retries use exponential backoff with jitter and only for 429 and 5xx responses. Transient database errors are retried briefly. After the budget is spent the API returns a clear 503, not a hang.
- **Connection management:** a small pool per task with pre-ping, sized so that the maximum number of tasks cannot exhaust `max_connections` on the chosen instance class.
- **Autoscaling:** target tracking on CPU, minimum 1 and maximum 3 tasks. Load tested once against the mock provider (so the test costs nothing in LLM usage) to show scale-out.
- **Graceful shutdown:** the container handles SIGTERM and the ALB deregistration delay is set so in-flight requests complete during deploys.
- **Database recovery:** automated backups with point-in-time recovery, rehearsed with a timed restore drill (see runbook). Multi-AZ is documented as the production design and not deployed.

## 10. Infrastructure as code

Terraform modules: `network`, `ecr`, `alb`, `ecs`, `rds`, `s3`, `iam`, `monitoring`. A single `dev` environment is deployed. A `prod` variable file may exist as a design but is not deployed unless stated in the README. The dev environment runs the `mock` provider by default; a variable switches it to `openai` for demos.

Implementation lives in `infrastructure/terraform/`. [deployment.md](deployment.md) lists where the current code differs from this design (for example, the least-privilege database role and the separate migration execution role are not implemented yet).

## 11. Cost and teardown

- Hourly or monthly items: ALB, Fargate tasks, the RDS instance with its storage and backups. LLM usage is negligible because the default provider is the mock.
- No NAT Gateway, deliberately.
- An AWS budget alert is created first. After every session run `terraform destroy`. A stopped RDS instance is only paused temporarily, so destroy rather than stop.
- The point-in-time restore drill creates a second instance; delete it as soon as the drill is recorded.
- Real figures from Cost Explorer will be recorded here after deployment.

## 12. Design decisions

| Decision | Alternatives considered | Reason |
|---|---|---|
| Minimal application, no retrieval features | Full RAG pipeline | The goal is to demonstrate deployment and operations. Application depth would add scope without adding evidence of cloud skills |
| `mock` and `openai` providers | One hard-wired provider | CI, local runs and load tests are free and deterministic; the real provider is a configuration switch |
| ECS Fargate | EKS, Lambda, App Runner, EC2 + Nginx | Shows containers, networking, IAM, autoscaling and deployments without cluster operations overhead. EKS would be a later extension, not part of v1 |
| RDS PostgreSQL | DynamoDB, SQLite on EFS | The most common relational database in practice, and it gives real administration work to demonstrate (backup, tuning, roles). Costs an always-on instance, accepted because the environment is destroyed after use |
| Single-AZ dev instance | Multi-AZ, Aurora | Keeps cost low; Multi-AZ documented as the production design |
| Migrations as a one-off ECS task in the pipeline | Run on app startup, manual | Keeps DDL out of the running service, lets the service role have no DDL rights, and fails the pipeline early |
| Tasks in public subnets, locked to ALB | Private subnets with NAT | Removes NAT cost; risk is limited by the security group. Production variant documented |
| GitHub OIDC | IAM user access keys in GitHub Secrets | No long-lived credentials; trust limited to repository and branch |
| Manual Terraform apply | Auto-apply on merge | Prevents unreviewed infrastructure and IAM changes |
| Liveness-only ALB health check | Check the database in the ALB health check | Prevents a database incident from cascading into task restarts |

## 13. Known limitations and future work

- Single region, single environment deployed, single-AZ database.
- No end-user authentication and no per-user data isolation.
- The application is a demonstration workload, not a product.
- Future: HTTPS with a custom domain, Cognito, WAF, private subnets with VPC endpoints, Multi-AZ and cross-region snapshot copy, Bedrock as a third provider using the task role, an EKS variant of the same image.

## 14. Evidence checklist

Collected in `docs/evidence/` as each item is completed:

- [ ] Local run with Docker Compose (app and PostgreSQL) and passing tests
- [ ] `terraform apply` output and the resources in the AWS console
- [ ] ALB URL answering a chat request
- [ ] Successful GitHub Actions run (CI and deploy, including the migration step)
- [ ] Secret injected without appearing in the repository or logs
- [ ] Database roles and privileges verified (app role cannot run DDL)
- [ ] Point-in-time restore drill with measured recovery time
- [ ] Query tuning with `EXPLAIN ANALYZE` before and after
- [ ] CloudWatch dashboard with real traffic, including database panels
- [ ] An alarm firing and the notification received
- [ ] A failed deployment rolled back automatically
- [ ] Scale-out under load
- [ ] Cost Explorer screenshot and `terraform destroy` output
