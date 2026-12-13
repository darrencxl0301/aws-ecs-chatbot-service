# aws-ecs-chatbot-service

**A small chat API used to show how a service is deployed, secured, delivered, monitored and recovered on AWS.**
The application is deliberately minimal. The engineering around it is the point: containers on ECS Fargate, PostgreSQL on RDS with tested backups and tuned queries, Terraform, GitHub Actions with OIDC, Secrets Manager, CloudWatch and automatic rollback.

> **Status: design phase.** Every capability below carries one of four labels, so a reader can always tell what was built in this repository and what is knowledge from elsewhere:
> ✅ deployed here, with evidence in `docs/evidence/` · 🧪 practised in AWS Academy labs, not re-deployed here · 📐 design only · ⬜ planned

## Background and scope

I completed the AWS Academy [Cloud Foundations](https://www.credly.com/go/Gow439Yi) (20 hours) and [Cloud Architecting](https://www.credly.com/go/iNZ3rhz2) (60 hours) programmes, with badges issued in January 2025. These are AWS Academy course badges, not AWS Certification exams, and the labs behind them run in sandboxed environments. This repository turns that background into one end-to-end, production-style project, and the status table below separates what is deployed and evidenced here from what I have practised only in labs.

**What this project is not:** an AI showcase. The service calls an LLM through a thin provider interface (a free `mock` provider by default, `openai` for demos) and has no retrieval or model code. My machine-learning work is in my [other repositories](https://github.com/darrencxl0301).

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
| Local app with Docker Compose (app + PostgreSQL) and tests | ⬜ planned | |
| Terraform: network, ECR, ECS, ALB, RDS, S3, IAM | ⬜ planned | |
| Deployed on ECS Fargate, reachable via ALB | ⬜ planned | |
| RDS PostgreSQL in private subnets, schema applied by migrations | ⬜ planned | |
| Database roles separated, app role cannot run DDL | ⬜ planned | |
| CI: lint, test (real PostgreSQL), build on pull request | ⬜ planned | |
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
│   └── seed_bench.py   # synthetic data for query-tuning experiments
├── .github/workflows/
│   ├── ci.yml          # pull request: lint, test, build, terraform plan
│   └── deploy.yml      # main: build, push, migrate, deploy, smoke test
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
| M1 | App and PostgreSQL run locally in Docker Compose | `POST /chat` stores and returns a conversation; tests pass |
| M2 | First manual deploy: RDS and ECS Fargate by hand | Public ALB URL answers; the moving parts are understood |
| M3 | Everything in Terraform | `terraform apply` builds it, `terraform destroy` removes it |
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

_To be written in M3 as `docs/deployment.md`._

## Cost and teardown

The ALB, Fargate tasks and RDS instance are billed while they exist. The environment is created for testing and demos and removed afterwards with `terraform destroy`. An AWS budget alert is configured before anything is deployed. Real cost figures will be added in M7.
