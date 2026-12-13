# aws-ecs-chatbot-service

**A small chat API used to show how a service is deployed, secured, delivered, monitored and recovered on AWS.**
The application is deliberately minimal. The engineering around it is the point: containers on ECS Fargate, PostgreSQL on RDS with tested backups and tuned queries, Terraform, GitHub Actions with OIDC, Secrets Manager, CloudWatch and automatic rollback.

> **Status: M1 complete** (application, Docker Compose, CI). Deployment to AWS is next. Every capability below carries one of four labels, so a reader can always tell what was built here and what is knowledge from elsewhere:
> ✅ done here, with evidence in [`docs/evidence/`](docs/evidence/) · 📚 covered in AWS Academy coursework, not built here · 📐 design only · ⬜ planned

## Background and scope

I completed the AWS Academy [Cloud Foundations](https://www.credly.com/go/Gow439Yi) (20 hours) and [Cloud Architecting](https://www.credly.com/go/iNZ3rhz2) (60 hours) programmes, with badges issued in January 2025. These are AWS Academy course badges, not AWS Certification exams, and the labs behind them run in sandboxed environments. This repository turns that background into one end-to-end, production-style project, and the tables below separate what is built and evidenced here from what I have only studied in coursework.

**What this project is not:** an AI showcase. The service calls an LLM through a thin provider interface (a free `mock` provider by default, `openai` for demos) and has no retrieval or model code. My machine-learning work is in my [other repositories](https://github.com/darrencxl0301).

## Coursework scope and how this repository relates to it

The two courses are broad. This table lists what they cover, based on the published AWS Academy course outlines (the exact module list can differ between course versions), and where each area appears in this repository. Areas marked 📚 were studied in coursework and are **not** built here, so they are not claimed as project experience.

| Area | Covered in coursework | In this repository | Status |
|---|---|---|---|
| Networking | VPC, subnets, security groups (Foundations, Architecting) | VPC across 2 AZs, public and private subnets, security-group chain, S3 gateway endpoint | ⬜ M2–M3 |
| Multi-network connectivity | VPC peering, Transit Gateway, VPN, Direct Connect (Architecting) | Not used | 📚 |
| Containers | ECS, ECR (both) | Docker image in ECR, ECS Fargate behind an ALB | ⬜ M2–M3 |
| Other compute | EC2, Lambda, Elastic Beanstalk (both) | Not used; Fargate chosen instead, see [design decisions](docs/architecture.md) | 📚 |
| Storage | S3, EBS, EFS (both) | S3 uploads through an IAM role | ⬜ M2 |
| Databases | RDS (both); DynamoDB, Aurora, Redshift | RDS PostgreSQL in private subnets, role separation, tuning | ⬜ M2, M6 |
| Security and identity | IAM, shared responsibility (both); KMS, Cognito, Organizations (Architecting) | IAM roles, GitHub OIDC, Secrets Manager, encryption at rest and in transit | ⬜ M2–M4 |
| Monitoring, elasticity, availability | CloudWatch, ELB, Auto Scaling (both); multi-AZ design, Route 53 failover (Architecting) | CloudWatch dashboard and alarms, ALB, ECS autoscaling, automatic rollback; Multi-AZ database as design only | ⬜ M5, 📐 |
| Infrastructure as code | CloudFormation (Architecting) | Terraform, a different tool for the same practice | ⬜ M3 |
| Disaster recovery | Backup strategies, RPO and RTO (Architecting) | Point-in-time and snapshot restore drill with measured RTO and RPO; cross-region copy as design only | ⬜ M6, 📐 |
| Caching and decoupling | CloudFront, ElastiCache, SQS, SNS (Architecting) | Not used | 📚 |
| Serverless and data engineering | Lambda, API Gateway, Step Functions, batch and streaming ingestion patterns (Architecting) | Not used | 📚 |
| Cost and architecture principles | Pricing and billing (Foundations); Well-Architected Framework (both) | Budget alert, teardown after use, [design decisions with trade-offs](docs/architecture.md) | ⬜ M2, 📐 |

## Architecture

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

## What this project demonstrates

| Skill | How it is shown | Where to read |
|---|---|---|
| Container deployment | Dockerised FastAPI on ECS Fargate behind an ALB, autoscaling, graceful shutdown | [Architecture](docs/architecture.md) sections 4, 5, 9 |
| Database administration | RDS PostgreSQL in private subnets, role separation, point-in-time recovery drill with measured recovery time, index tuning with before/after plans | [DBA runbook](docs/dba-runbook.md) |
| Security | IAM least privilege, GitHub OIDC (no stored AWS keys), Secrets Manager, security-group chain, encryption and TLS | [Architecture](docs/architecture.md) section 6 |
| CI/CD | Pull request checks, build and push to ECR, database migrations as a pipeline step, deploy with smoke test | [Architecture](docs/architecture.md) section 7 |
| Infrastructure as code | Everything created and destroyed by Terraform | `infrastructure/terraform/` |
| Monitoring and reliability | CloudWatch dashboard and alarms (app, ALB, database), health checks, timeouts and retries, automatic rollback | [Architecture](docs/architecture.md) sections 8, 9 |
| Cost awareness | No NAT Gateway, teardown after every session, free mock provider for tests and load tests, documented trade-offs | [Architecture](docs/architecture.md) sections 11, 12 |

## Tech stack

| Area | Choice |
|---|---|
| Backend | Python, FastAPI, Alembic migrations |
| Database | Amazon RDS for PostgreSQL |
| Compute | Docker, Amazon ECR, Amazon ECS on Fargate, Application Load Balancer |
| Storage | Amazon S3 (uploaded files) |
| LLM access | Provider interface: `mock` (default) and `openai` |
| Secrets and identity | AWS Secrets Manager, IAM roles, GitHub OIDC |
| Observability | CloudWatch Logs, metrics, dashboard, alarms (SNS email), RDS Performance Insights |
| IaC and delivery | Terraform, GitHub Actions |

## Status

| Capability | Status | Evidence |
|---|---|---|
| Local app with Docker Compose (app + PostgreSQL) and tests | ✅ | [curl output](docs/evidence/m1-local-curl.png), [container logs](docs/evidence/m1-compose-logs.png) |
| Terraform formatted and validated in CI (`fmt`, `init`, `validate`) | ✅ | [Actions run](https://github.com/darrencxl0301/aws-ecs-chatbot-service/actions/runs/49125376058) |
| Terraform: network, ECR, ECS, ALB, RDS, S3, IAM, monitoring | ⬜ code written, not yet applied | [`infrastructure/terraform/`](infrastructure/terraform), [deployment guide](docs/deployment.md) |
| Deployed on ECS Fargate, reachable via ALB | ⬜ planned | |
| RDS PostgreSQL in private subnets, schema applied by migrations | ⬜ planned | |
| Database roles separated, app role cannot run DDL | ⬜ planned | |
| CI: lint, tests on real PostgreSQL, migration check, Docker build | ✅ | [Actions run](docs/evidence/m1-ci-green.png) |
| CD: push to main builds, migrates, deploys, smoke tests | ⬜ planned | |
| Secrets Manager injected at task start | ⬜ planned | |
| Point-in-time recovery drill with measured RTO and RPO | ⬜ planned | |
| Query tuning with `EXPLAIN ANALYZE` before and after | ⬜ planned | |
| CloudWatch dashboard and alarms | ⬜ planned | |
| Autoscaling (target tracking), shown with a load test | ⬜ planned | |
| Automatic rollback via ECS deployment circuit breaker | ⬜ planned | |
| HTTPS (needs a domain and ACM certificate) | ⬜ optional | |
| User authentication | ❌ out of scope for v1 | |
| Multi-AZ database, cross-region backups | 📐 design only | |

## Evidence

Every ✅ above links to a file in [`docs/evidence/`](docs/evidence/). The main ones are shown here and are added as each milestone is completed.

**M1: the Compose stack answers requests, and CI is green**

<img src="docs/evidence/m1-local-curl.png" width="720" alt="curl returns ready from /readyz and a reply from POST /chat">

<img src="docs/evidence/m1-ci-green.png" width="720" alt="GitHub Actions run for the M1 commit passing in 37 seconds">

## Repository layout (target)

```text
aws-ecs-chatbot-service/
├── backend/
│   ├── api/            # FastAPI routes, /healthz, /readyz
│   ├── providers/      # LLM provider interface (mock, openai)
│   └── tests/
├── db/
│   └── migrations/     # Alembic versions
├── infrastructure/
│   └── terraform/      # modules: network, ecr, alb, ecs, rds, s3, iam, monitoring
├── scripts/
│   ├── build_and_push.sh   # build the image and push it to ECR
│   ├── run_migration.sh    # run the migration as a one-off ECS task
│   └── smoke_test.sh       # /healthz, /readyz and /chat through the ALB
├── .github/workflows/
│   ├── ci.yml          # lint, tests on PostgreSQL, Docker build, terraform fmt and validate
│   └── deploy.yml      # (planned, M4) main: build, push, migrate, deploy, smoke test
├── docs/
│   ├── architecture.md
│   ├── dba-runbook.md
│   ├── deployment.md
│   └── evidence/       # screenshots, workflow runs, drill outputs
├── alembic.ini
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── requirements-dev.txt
├── .env.example
└── README.md
```

## Milestones

| # | Milestone | Done when |
|---|---|---|
| M1 ✅ | App and PostgreSQL run locally in Docker Compose | `POST /chat` stores and returns a conversation; tests pass |
| M2 | ~~First manual deploy by hand~~ Skipped: the first deployment goes through Terraform so resources exist for as short a time as possible | n/a |
| M3 | Everything in Terraform. **Code written; first apply pending** | `terraform apply` builds it, `terraform destroy` removes it |
| M4 | CI/CD with OIDC and migrations | A push to main updates the running service with no manual step |
| M5 | Observability and reliability | Dashboard, alarms, health checks, autoscaling under load, a demonstrated rollback |
| M6 | Database drills (optional) | Role verification, PITR and snapshot restore timed, tuning experiments recorded |
| M7 | Evidence and write-up | Screenshots, workflow runs, demo video, cost notes |

## Run locally

**With Docker Compose** (PostgreSQL, migrations and the app, using the free `mock` provider):

```bash
cp .env.example .env
docker compose up --build
```

Then, in another terminal:

```bash
curl -s localhost:8000/healthz
curl -s localhost:8000/readyz
curl -s -X POST localhost:8000/chat -H 'content-type: application/json' -d '{"message":"hello"}'
```

Interactive API documentation is at `http://localhost:8000/docs`. To use a real model, set `LLM_PROVIDER=openai` and `OPENAI_API_KEY` in `.env` (with a spend limit set at the provider).

**Tests and lint only** (no Docker needed; uses a temporary SQLite database):

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -q
ruff check . && ruff format --check .
```

CI runs the same tests against a real PostgreSQL service container, after applying the migrations and checking that the models match them.

## API

| Endpoint | Purpose |
|---|---|
| `GET /healthz` | Liveness (used by the load balancer) |
| `GET /readyz` | Readiness, checks the database |
| `POST /chat` | Body `{"message": "...", "session_id": "optional"}`; returns the reply and the session id |
| `GET /sessions/{id}/messages` | Conversation history |
| `POST /files`, `GET /files` | Upload a file (local directory, or S3 in the cloud) and list uploads |

## Deploy to AWS

Step-by-step guide: [docs/deployment.md](docs/deployment.md). In short: `terraform apply -target=module.ecr`, `scripts/build_and_push.sh`, `terraform apply`, `scripts/run_migration.sh`, `scripts/smoke_test.sh`, then `terraform destroy`.

## Cost and teardown

The ALB, Fargate tasks and RDS instance are billed while they exist. The environment is created for testing and demos and removed afterwards with `terraform destroy`. An AWS budget alert is configured before anything is deployed. Real cost figures will be added in M7.
