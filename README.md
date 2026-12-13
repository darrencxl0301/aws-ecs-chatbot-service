# aws-ecs-rag-chatbot

**A RAG chatbot built to show how a service is deployed, secured, delivered, monitored and recovered on AWS.**
The application is deliberately small. The engineering around it is the point: containers on ECS Fargate, PostgreSQL on RDS with tested backups and tuned queries, Terraform, GitHub Actions with OIDC, Secrets Manager, CloudWatch and automatic rollback.

> **Status: design phase.** Every capability below carries one of four labels, so a reader can always tell what was built in this repository and what is knowledge from elsewhere:
> ✅ deployed here, with evidence in `docs/evidence/` · 🧪 practised in AWS Academy labs, not re-deployed here · 📐 design only · ⬜ planned

## Background and scope

I completed the AWS Academy [Cloud Foundations](https://www.credly.com/go/Gow439Yi) (20 hours) and [Cloud Architecting](https://www.credly.com/go/iNZ3rhz2) (60 hours) programmes, with badges issued in January 2025. These are AWS Academy course badges, not AWS Certification exams, and the labs behind them run in sandboxed environments. This repository turns that background into one end-to-end, production-style project, and the status table below separates what is deployed and evidenced here from what I have practised only in labs.

## Architecture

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

## What this project demonstrates

| Skill | How it is shown | Where to read |
|---|---|---|
| Container deployment | Dockerised FastAPI on ECS Fargate behind an ALB, autoscaling, graceful shutdown | [Architecture](docs/architecture.md) sections 4, 5, 9 |
| Database administration | RDS PostgreSQL in private subnets, role separation, point-in-time recovery drill with measured recovery time, index tuning with before/after plans | [DBA runbook](docs/dba-runbook.md) |
| Security | IAM least privilege, GitHub OIDC (no stored AWS keys), Secrets Manager, security-group chain, encryption and TLS | [Architecture](docs/architecture.md) section 6 |
| CI/CD | Pull request checks, build and push to ECR, database migrations as a pipeline step, deploy with smoke test | [Architecture](docs/architecture.md) section 7 |
| Infrastructure as code | Everything created and destroyed by Terraform | `infrastructure/terraform/` |
| Monitoring and reliability | CloudWatch dashboard and alarms (app, ALB, database), health checks, timeouts and retries, automatic rollback | [Architecture](docs/architecture.md) sections 8, 9 |
| Cost awareness | No NAT Gateway, no OpenSearch Serverless, teardown after every session, documented trade-offs | [Architecture](docs/architecture.md) sections 11, 12 |

## Tech stack

| Area | Choice |
|---|---|
| Backend | Python, FastAPI, Alembic migrations |
| Frontend | Minimal static chat and upload page served by FastAPI |
| Database | Amazon RDS for PostgreSQL with pgvector (chat history, documents, vectors) |
| Compute | Docker, Amazon ECR, Amazon ECS on Fargate, Application Load Balancer |
| Storage | Amazon S3 (original documents) |
| LLM | OpenAI API by default, Amazon Bedrock as an alternative provider |
| Secrets and identity | AWS Secrets Manager, IAM roles, GitHub OIDC |
| Observability | CloudWatch Logs, metrics, dashboard, alarms (SNS email), RDS Performance Insights |
| IaC and delivery | Terraform, GitHub Actions |

## Status

| Capability | Status | Evidence |
|---|---|---|
| Local app with Docker Compose (app + PostgreSQL) | ⬜ planned | |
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
| Autoscaling (target tracking) | ⬜ planned | |
| Automatic rollback via ECS deployment circuit breaker | ⬜ planned | |
| HTTPS (needs a domain and ACM certificate) | ⬜ optional | |
| User authentication | ❌ out of scope for v1 | |
| Multi-AZ database, cross-region backups | 📐 design only | |

## Repository layout (target)

```text
aws-ecs-rag-chatbot/
├── backend/
│   ├── api/            # FastAPI routes, /healthz, /readyz
│   ├── rag/            # chunking, embedding, retrieval
│   ├── providers/      # LLM provider interface (OpenAI, Bedrock)
│   └── tests/
├── db/
│   └── migrations/     # Alembic versions
├── frontend/           # static chat and upload page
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
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## Milestones

| # | Milestone | Done when |
|---|---|---|
| M1 | App and PostgreSQL run locally in Docker Compose | Upload a document, ask a question, get a grounded answer |
| M2 | First manual deploy: RDS and ECS Fargate by hand | Public ALB URL answers; the moving parts are understood |
| M3 | Everything in Terraform | `terraform apply` builds it, `terraform destroy` removes it |
| M4 | CI/CD with OIDC and migrations | A push to main updates the running service with no manual step |
| M5 | Observability and reliability | Dashboard, alarms, health checks, autoscaling, a demonstrated rollback |
| M6 | Database drills | Role verification, PITR and snapshot restore timed, tuning experiments recorded |
| M7 | Evidence and write-up | Screenshots, workflow runs, demo video, cost notes |
| Optional | Event-driven ingestion pipeline | S3 → Lambda → EventBridge, with the NAT cost trade-off documented |

## Run locally

_To be written in M1._

## Deploy to AWS

_To be written in M3 as `docs/deployment.md`._

## Cost and teardown

The ALB, Fargate tasks and RDS instance are billed while they exist. The environment is created for testing and demos and removed afterwards with `terraform destroy`. An AWS budget alert is configured before anything is deployed. Real cost figures will be added in M7.
