# Architecture

> Design document. Nothing here is claimed as implemented until it is marked ✅ in the README status table with evidence.

## 1. Overview

```mermaid
flowchart LR
    User(["User / Browser"]) -->|"HTTP(S)"| ALB["Application Load Balancer"]

    subgraph VPC["VPC, 2 Availability Zones"]
        ALB --> SVC["ECS Fargate service<br/>FastAPI + static UI"]
        SVC -->|"SQL + pgvector, SG-restricted"| RDS[("RDS PostgreSQL<br/>private subnets")]
    end

    SVC -->|"original documents"| S3[("S3")]
    SVC -->|"chat + embeddings"| LLM{{"OpenAI API or Amazon Bedrock"}}
    SM["Secrets Manager"] -.->|"injected at task start"| SVC
    SVC -->|"logs + custom metrics"| CW["CloudWatch"]
    RDS -->|"metrics + Performance Insights"| CW
    CW -->|"alarms"| SNS["SNS email"]

    GH["GitHub Actions"] -->|"OIDC role: push image"| ECR["ECR"]
    GH -->|"migrate, then update service"| SVC
    ECR -.->|"image pull"| SVC
```

## 2. Request and data flows

**Chat request**
1. Browser sends the question to `POST /chat` through the ALB.
2. The service embeds the question and runs a cosine-similarity query against `chunks.embedding` (pgvector) to get the top-k chunks.
3. It builds a prompt from those chunks and calls the LLM provider.
4. The answer and its source chunks are returned and the turn is written to `messages`.

**Document ingestion**
1. `POST /documents` stores the original file in S3 under `documents/` and inserts a `documents` row with `status = pending`.
2. A background task inside the service chunks the text, creates embeddings and inserts rows into `chunks`, then sets `status = ready` (or `failed` with the error). The step is idempotent, and rows left `pending` after a restart are picked up again at startup.
3. Because the vectors live in the database, every task sees new content immediately. There is no index file to distribute.

**Why ingestion is not a Lambda in v1:** a Lambda inside the VPC needs a NAT Gateway or VPC endpoints to reach the LLM API, and a Lambda outside the VPC cannot reach the private database. An S3 → Lambda → EventBridge pipeline is a stretch goal that comes with that cost.

## 3. Data model (PostgreSQL)

```text
documents(id, filename, s3_key, status, error, created_at)
chunks(id, document_id → documents, chunk_index, content, embedding vector(1536))
sessions(id, created_at)
messages(id, session_id → sessions, role, content, tokens_in, tokens_out, created_at)
```

- Indexes: HNSW on `chunks.embedding` (cosine), B-tree on `chunks(document_id)` and on `messages(session_id, created_at)`.
- The embedding dimension is fixed by the embedding model (1536 for OpenAI `text-embedding-3-small`). Switching to a model with a different dimension means re-embedding.
- Schema changes go through versioned migrations (Alembic) run by the pipeline, never by hand.

## 4. Components

| Component | Role | Notes |
|---|---|---|
| ECS Fargate service | Runs the FastAPI container | 1 to 3 tasks, rolling deployment |
| ALB | Public entry point and health-based routing | Health check on `/healthz` |
| ECR | Image registry | Scan on push, lifecycle policy keeps recent images |
| RDS PostgreSQL | Relational data and vector search (pgvector) | Private subnets, encrypted, automated backups. Details in [dba-runbook.md](dba-runbook.md) |
| S3 | Original documents | Private, encrypted, public access blocked, versioning on |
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
| Service task role | Used by the application code | Read/write specific S3 prefix, `bedrock:InvokeModel` for chosen models only if Bedrock is enabled |
| Migration execution role | Used by the one-off migration task | Pull from ECR, write logs, read the RDS-managed master secret. The running service cannot read it |

Database
- Three database roles: an admin (RDS-managed master, used only by migrations), `app_rw` (DML on application tables, no DDL) and `readonly`. See the runbook for the privilege matrix.
- Encrypted at rest, TLS enforced with `rds.force_ssl`, not publicly accessible, master password managed by RDS in Secrets Manager so it never appears in Terraform state or the repository.

Other controls
- The LLM key lives only in Secrets Manager. `.env` is git-ignored and secret scanning with push protection is enabled on the repository.
- S3: block public access, default encryption, bucket policy denying non-TLS requests.
- Container runs as a non-root user; image scanned on push.
- Terraform state in a private, versioned S3 bucket with locking enabled.
- End-user authentication is out of scope for v1. Future option: Cognito in front of the ALB.

## 7. CI/CD

**Pull request (`ci.yml`)**: lint, unit tests against a real PostgreSQL with pgvector (service container), Docker build, `terraform fmt`, `validate` and `plan` (plan output posted to the PR).

**Push to `main` (`deploy.yml`)**
1. Assume the deploy role through OIDC.
2. Build the image, tag with the git SHA, push to ECR.
3. Run database migrations as a one-off ECS task and wait for it. A non-zero exit stops the pipeline before any traffic is affected.
4. Register a new task definition revision with the new image and update the service.
5. Wait for service stability. If new tasks fail health checks, the deployment circuit breaker rolls back automatically.
6. Smoke test `/readyz` through the ALB; fail the workflow if the app cannot reach its database.

Migration rule: schema changes must be backward compatible with the previous app version (add first, remove later), because an application rollback does not roll back the schema.

Infrastructure changes (`terraform apply`) are a manual `workflow_dispatch` with an approval step, so a merge cannot silently change networking or IAM.

## 8. Observability

| Signal | Source | Purpose |
|---|---|---|
| Application logs | `awslogs` driver to CloudWatch Logs, JSON format with request id | Debugging, audit |
| CPU and memory | ECS service metrics | Capacity and autoscaling |
| Request count, 5xx, p95 latency | ALB metrics | User-facing health |
| LLM latency, LLM errors, tokens in/out, retrieval latency | Custom metrics via CloudWatch Embedded Metric Format (structured log lines, no extra IAM) | AI-specific behaviour and cost |
| RDS CPU, FreeableMemory, FreeStorageSpace, DatabaseConnections, Read/Write latency | RDS metrics | Database health |
| Top SQL and wait events | RDS Performance Insights, `pg_stat_statements` | Query-level diagnosis |

Alarms (initial thresholds, to be tuned from real traffic): ALB 5xx rate, p95 target response time, unhealthy host count, ECS CPU, LLM error count, RDS CPU, low free storage, high connection count. All notify through SNS email. One dashboard shows application, ALB and database panels together.

## 9. Reliability

- **Health checks:** `/healthz` is liveness only (the process can serve requests) and is what the ALB uses. It deliberately does not touch the database, so a database outage does not make ECS kill healthy tasks and turn a partial failure into a full one. `/readyz` checks the database and is used by the post-deploy smoke test and the dashboard.
- **Rollback:** ECS deployment circuit breaker with rollback enabled; a bad release is demonstrated deliberately and captured as evidence.
- **Timeouts and retries:** LLM calls have a hard timeout; retries use exponential backoff with jitter and only for 429 and 5xx responses. Transient database errors are retried briefly. After the budget is spent the API returns a clear 503, not a hang.
- **Connection management:** a small pool per task with pre-ping, sized so that the maximum number of tasks cannot exhaust `max_connections` on the chosen instance class.
- **Autoscaling:** target tracking on CPU, minimum 1 and maximum 3 tasks. Load tested once to show scale-out.
- **Graceful shutdown:** the container handles SIGTERM and the ALB deregistration delay is set so in-flight requests complete during deploys.
- **Database recovery:** automated backups with point-in-time recovery, rehearsed with a timed restore drill (see runbook). Multi-AZ is documented as the production design and not deployed.

## 10. Infrastructure as code

Terraform modules: `network`, `ecr`, `alb`, `ecs`, `rds`, `s3`, `iam`, `monitoring`. A single `dev` environment is deployed. A `prod` variable file may exist as a design but is not deployed unless stated in the README.

## 11. Cost and teardown

- Hourly or monthly items: ALB, Fargate tasks, the RDS instance with its storage and backups.
- No NAT Gateway and no OpenSearch Serverless, deliberately.
- An AWS budget alert is created first. After every session run `terraform destroy`. A stopped RDS instance is only paused temporarily, so destroy rather than stop.
- The point-in-time restore drill creates a second instance; delete it as soon as the drill is recorded.
- Real figures from Cost Explorer will be recorded here after deployment.

## 12. Design decisions

| Decision | Alternatives considered | Reason |
|---|---|---|
| ECS Fargate | EKS, Lambda, App Runner, EC2 + Nginx | Shows containers, networking, IAM, autoscaling and deployments without cluster operations overhead. EKS would be a later extension, not part of v1 |
| RDS PostgreSQL with pgvector for relational data and vectors | S3-hosted index, OpenSearch Serverless, DynamoDB | One database to operate and back up, consistent view across tasks, and it gives real administration work to demonstrate (backup, tuning, roles). Costs an always-on instance, accepted because the environment is destroyed after use |
| Single-AZ dev instance | Multi-AZ, Aurora | Keeps cost low; Multi-AZ documented as the production design |
| Migrations as a one-off ECS task in the pipeline | Run on app startup, manual | Keeps DDL out of the running service, lets the service role have no DDL rights, and fails the pipeline early |
| LLM provider interface (OpenAI, Bedrock) | One hard-wired provider | Default uses an API key from Secrets Manager; Bedrock path uses the task role and needs no key. Switching is configuration |
| Tasks in public subnets, locked to ALB | Private subnets with NAT | Removes NAT cost; risk is limited by the security group. Production variant documented |
| GitHub OIDC | IAM user access keys in GitHub Secrets | No long-lived credentials; trust limited to repository and branch |
| Manual Terraform apply | Auto-apply on merge | Prevents unreviewed infrastructure and IAM changes |
| Liveness-only ALB health check | Check the database in the ALB health check | Prevents a database incident from cascading into task restarts |

## 13. Known limitations and future work

- Single region, single environment deployed, single-AZ database.
- No end-user authentication; no per-user document isolation.
- Ingestion runs inside the API process; a dedicated worker or a Lambda pipeline is future work.
- Changing the embedding model requires re-embedding all chunks.
- Future: HTTPS with a custom domain, Cognito, WAF, private subnets with VPC endpoints, Multi-AZ and cross-region snapshot copy, EKS variant of the same image.

## 14. Evidence checklist

Collected in `docs/evidence/` as each item is completed:

- [ ] Local run with Docker Compose (app and PostgreSQL)
- [ ] `terraform apply` output and the resources in the AWS console
- [ ] ALB URL answering a grounded question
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
