<p align="center">
  <img src="docs/images/hero.svg" alt="aws-ecs-chatbot-service: a delivery pipeline above a request path from browser to load balancer, ECS Fargate and PostgreSQL, with five headline results" width="100%">
</p>

<p align="center">
  <a href="https://github.com/darrencxl0301/aws-ecs-chatbot-service/actions/workflows/ci.yml"><img src="https://github.com/darrencxl0301/aws-ecs-chatbot-service/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <img src="https://img.shields.io/badge/AWS-ECS%20Fargate%20%C2%B7%20RDS%20%C2%B7%20ALB-232f3e" alt="AWS ECS Fargate, RDS, ALB">
  <img src="https://img.shields.io/badge/IaC-Terraform-7b42bc" alt="Terraform">
  <img src="https://img.shields.io/badge/CI%2FCD-GitHub%20Actions%20%2B%20OIDC-2088ff" alt="GitHub Actions with OIDC">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"></a>
</p>

**A small chat API used to show how a service is deployed, secured, delivered, monitored and recovered on AWS.**
The application is deliberately minimal. The engineering around it is the point: containers on ECS Fargate, PostgreSQL on RDS, Terraform, GitHub Actions with OIDC, Secrets Manager, CloudWatch, autoscaling and automatic rollback.

> **Status: M1, the AWS deployment (M3), the GitHub Actions pipeline with OIDC (M4) and the autoscaling and rollback demonstrations (M5) are done and evidenced.** Database drills (M6) and the final write-up (M7) are still to do. Every capability below carries one of four labels, so a reader can always tell what was built here and what is knowledge from elsewhere:
> ✅ done here, with evidence in [`docs/evidence/`](docs/evidence/) · 📚 covered in AWS Academy coursework, not built here · 📐 design only · ⬜ planned

## At a glance

- **Deployed for real, twice.** `terraform apply` built 58 and then 61 resources on AWS (VPC, ALB, ECS Fargate, RDS PostgreSQL, S3, Secrets Manager, CloudWatch, IAM) and `terraform destroy` removed them after each session.
- **Delivered without a stored AWS key.** A push to `main` builds, migrates, rolls out and smoke tests through GitHub OIDC.
- **Scaled and recovered, with numbers.** Autoscaling took the service from 1 to 3 tasks under load, and ECS rolled a deliberately broken release back on its own.
- **Honest about scope.** Every row below is labelled built, planned, design only or coursework, and every built row links to evidence.

## See it work

### It scales out under load

One 0.25 vCPU task saturates at about 29 requests per second. Target tracking on CPU added a second task after roughly six minutes and a third near the end, and throughput followed while latency fell. Data and screenshots: [load test output](docs/evidence/m5-load-test.txt), [3 of 3 tasks running](docs/evidence/m5-ecs-cluster-3-tasks.png).

<img src="docs/images/scaling.png" width="860" alt="Two stacked charts: requests per second rising from about 29 to 60 to 89 as tasks are added, and p50 and p95 latency falling">

### It stops a broken release by itself

A release whose container exits immediately was rolled out on purpose. ECS could not start the new tasks, declared the deployment failed after 167 seconds and went back to the previous revision. The three healthy tasks of the previous release stayed running throughout. Output and console view: [rollback output](docs/evidence/m5-rollback-output.txt), [ECS events](docs/evidence/m5-rollback-events.png).

<img src="docs/images/rollback.png" width="860" alt="Chart: the previous release holds 3 running tasks while failed-to-start tasks of the new release climb to 4 and ECS declares the deployment failed">

### Delivery: push to main, no stored keys

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer
    participant GH as GitHub Actions
    participant STS as AWS STS
    participant ECR as ECR
    participant ECS as ECS service
    participant ALB as Load balancer

    Dev->>GH: git push to main
    GH->>STS: OIDC token (subject pins this repository and branch)
    STS-->>GH: temporary credentials, one hour
    GH->>ECR: push image tagged with the commit
    GH->>ECS: run the migration as a one-off task
    GH->>ECS: register a new revision and update the service
    ECS->>ALB: new tasks join, old tasks drain
    GH->>ALB: smoke test /healthz, /readyz, /chat
    Note over ECS,ALB: if the new tasks fail to start, the circuit breaker rolls back
```

### Every session ends with a destroy

```mermaid
flowchart LR
    A["push the image<br/>to ECR"] --> B["terraform apply<br/>(61 resources)"] --> C["migrate and<br/>smoke test"] --> D["release through<br/>GitHub Actions"] --> E["load test:<br/>autoscaling"] --> F["bad release:<br/>rollback"] --> G["terraform destroy,<br/>delete the IAM key"]
    classDef build fill:#e8f1fd,stroke:#257de0,color:#191919
    classDef drill fill:#fff1e8,stroke:#f47230,color:#191919
    classDef finish fill:#e9f6ec,stroke:#0a7d2c,color:#191919
    class A,B,C,D build
    class E,F drill
    class G finish
```

## Architecture

```mermaid
flowchart LR
    User(["User / browser / curl"]) -->|"HTTP"| ALB["Application Load Balancer"]

    subgraph VPC["VPC, 2 Availability Zones"]
        ALB --> SVC["ECS Fargate service<br/>FastAPI container, 1 to 3 tasks"]
        SVC -->|"SQL, security-group restricted"| RDS[("RDS PostgreSQL<br/>private subnets")]
    end

    SVC -->|"uploaded files"| S3[("S3")]
    SVC -->|"chat completions"| LLM{{"OpenAI API<br/>or mock provider"}}
    SM["Secrets Manager"] -.->|"injected at task start"| SVC
    SVC -->|"logs + metrics"| CW["CloudWatch"]
    RDS -->|"metrics"| CW
    CW -->|"alarms"| SNS["SNS email"]
    CW -.->|"CPU 50 percent target"| AS["Application Auto Scaling"]
    AS -.->|"1 to 3 tasks"| SVC

    GH["GitHub Actions"] -->|"OIDC role: push image"| ECR["ECR"]
    GH -->|"migrate, then update service"| SVC
    ECR -.->|"image pull"| SVC

    classDef edge fill:#e8f1fd,stroke:#257de0,color:#191919
    classDef data fill:#e9f6ec,stroke:#0a7d2c,color:#191919
    classDef ops fill:#fff1e8,stroke:#f47230,color:#191919
    class ALB,SVC edge
    class RDS,S3 data
    class CW,SNS,AS,GH,ECR,SM ops
```

**The network and the security-group chain.** Nothing reaches the database except the application tasks.

```mermaid
flowchart LR
    Net(("Internet")) -->|"port 80, allow-listed addresses"| ALB
    subgraph VPC["VPC, 2 Availability Zones"]
        subgraph Pub["Public subnets"]
            ALB["Load balancer<br/>ALB security group"] -->|"port 8000, from the ALB group only"| Task["Fargate tasks<br/>ECS security group"]
        end
        subgraph Priv["Private subnets"]
            DB[("RDS PostgreSQL<br/>RDS security group")]
        end
        Task -->|"port 5432, from the ECS group only"| DB
        Task -.->|"S3 gateway endpoint, no NAT Gateway"| S3[("S3")]
    end
    classDef edge fill:#e8f1fd,stroke:#257de0,color:#191919
    classDef data fill:#e9f6ec,stroke:#0a7d2c,color:#191919
    class ALB,Task edge
    class DB,S3 data
```

## Background and scope

I completed the AWS Academy [Cloud Foundations](https://www.credly.com/go/Gow439Yi) (20 hours) and [Cloud Architecting](https://www.credly.com/go/iNZ3rhz2) (60 hours) programmes, with badges issued in January 2025. These are AWS Academy course badges, not AWS Certification exams, and the labs behind them run in sandboxed environments. This repository turns that background into one end-to-end, production-style project, and the tables below separate what is built and evidenced here from what I have only studied in coursework.

**What this project is not:** an AI showcase. The service calls an LLM through a thin provider interface (a free `mock` provider by default, `openai` for demos) and has no retrieval or model code. My machine-learning work is in my [other repositories](https://github.com/darrencxl0301).

## Built here, or only studied?

<img src="docs/images/capabilities.svg" width="100%" alt="Capability map: twelve areas built here with evidence, three planned, one design only and four covered only in coursework">

## Coursework scope and how this repository relates to it

The two courses are broad. This table lists what they cover, based on the published AWS Academy course outlines (the exact module list can differ between course versions), and where each area appears in this repository. Areas marked 📚 were studied in coursework and are **not** built here, so they are not claimed as project experience.

| Area | Covered in coursework | In this repository | Status |
|---|---|---|---|
| Networking | VPC, subnets, security groups (Foundations, Architecting) | VPC across 2 AZs, public and private subnets, security-group chain, S3 gateway endpoint | ✅ VPC, subnets and routing: [VPC map](docs/evidence/m3-vpc-resource-map.png). Security-group rules are defined in [Terraform](infrastructure/terraform/modules/network/main.tf) |
| Multi-network connectivity | VPC peering, Transit Gateway, VPN, Direct Connect (Architecting) | Not used | 📚 |
| Containers | ECS, ECR (both) | Docker image in ECR, ECS Fargate behind an ALB | ✅ [evidence](docs/evidence/m3-ecs-service.png) |
| Other compute | EC2, Lambda, Elastic Beanstalk (both) | Not used; Fargate chosen instead, see [design decisions](docs/architecture.md) | 📚 |
| Storage | S3, EBS, EFS (both) | S3 uploads through an IAM role | ✅ [evidence](docs/evidence/m3-s3-upload.png) |
| Databases | RDS (both); DynamoDB, Aurora, Redshift | RDS PostgreSQL in private subnets, role separation, tuning | ✅ RDS deployed ([evidence](docs/evidence/m3-rds-instance.png)). ⬜ role separation and tuning (M6) |
| Security and identity | IAM, shared responsibility (both); KMS, Cognito, Organizations (Architecting) | IAM roles, GitHub OIDC, Secrets Manager, encryption at rest and in transit | ✅ IAM roles and Secrets Manager injection ([evidence](docs/evidence/m3-deploy-output.txt)). ✅ GitHub OIDC role used by the deploy pipeline, no stored keys ([evidence](docs/evidence/m4-deploy-pipeline.txt)) |
| Monitoring, elasticity, availability | CloudWatch, ELB, Auto Scaling (both); multi-AZ design, Route 53 failover (Architecting) | CloudWatch dashboard and alarms, ALB, ECS autoscaling, automatic rollback; Multi-AZ database as design only | ✅ dashboard and alarms ([evidence](docs/evidence/m3-dashboard-top.png)). ✅ autoscaling under load ([evidence](docs/evidence/m5-load-test.txt)) and automatic rollback ([evidence](docs/evidence/m5-rollback-output.txt)). 📐 Multi-AZ |
| Infrastructure as code | CloudFormation (Architecting) | Terraform, a different tool for the same practice | ✅ [evidence](docs/evidence/m3-deploy-output.txt) |
| Disaster recovery | Backup strategies, RPO and RTO (Architecting) | Point-in-time and snapshot restore drill with measured RTO and RPO; cross-region copy as design only | ⬜ M6, 📐 |
| Caching and decoupling | CloudFront, ElastiCache, SQS, SNS (Architecting) | Not used | 📚 |
| Serverless and data engineering | Lambda, API Gateway, Step Functions, batch and streaming ingestion patterns (Architecting) | Not used | 📚 |
| Cost and architecture principles | Pricing and billing (Foundations); Well-Architected Framework (both) | Budget alert, teardown after use, [design decisions with trade-offs](docs/architecture.md) | ✅ environment destroyed after use ([evidence](docs/evidence/m3-deploy-output.txt)). 📐 design decisions |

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
| Terraform: network, ECR, ECS, ALB, RDS, S3, IAM, monitoring | ✅ applied, 58 resources created | [`infrastructure/terraform/`](infrastructure/terraform), [apply output](docs/evidence/m3-deploy-output.txt), [deployment guide](docs/deployment.md) |
| `terraform destroy` removes everything | ✅ destroyed after both sessions (60 resources, then 63) | [first session](docs/evidence/m3-deploy-output.txt), [second session](docs/evidence/m5-destroy-output.txt) |
| Deployed on ECS Fargate, reachable via ALB | ✅ | [smoke test](docs/evidence/m3-deploy-output.txt), [ECS service](docs/evidence/m3-ecs-service.png), [healthy target](docs/evidence/m3-target-group-healthy.png) |
| RDS PostgreSQL in private subnets, schema applied by migrations | ✅ | [migration log](docs/evidence/m3-deploy-output.txt), [RDS instance](docs/evidence/m3-rds-instance.png), [VPC map](docs/evidence/m3-vpc-resource-map.png) |
| S3 uploads through the task role, no stored keys | ✅ | [uploaded object](docs/evidence/m3-s3-upload.png) |
| Database roles separated, app role cannot run DDL | ⬜ planned | |
| CI: lint, tests on real PostgreSQL, migration check, Docker build | ✅ | [Actions run](docs/evidence/m1-ci-green.png) |
| CD: push to main builds, migrates, deploys, smoke tests, through OIDC with no stored keys | ✅ [`deploy.yml`](.github/workflows/deploy.yml) and the [OIDC role](infrastructure/terraform/modules/github_oidc/main.tf). Two successful runs, after earlier failed runs that exposed a trust-policy mismatch | [run log and what failed first](docs/evidence/m4-deploy-pipeline.txt) |
| Secrets Manager injected at task start (RDS-managed database credentials) | ✅ | `/readyz` returns ready in the [smoke test](docs/evidence/m3-deploy-output.txt) |
| Point-in-time recovery drill with measured RTO and RPO | ⬜ planned | |
| Query tuning with `EXPLAIN ANALYZE` before and after | ⬜ planned | |
| CloudWatch dashboard and alarms | ✅ created and reporting. Alarm firing not yet exercised | [dashboard](docs/evidence/m3-dashboard-top.png), [alarms](docs/evidence/m3-cloudwatch-alarms.png) |
| Autoscaling (target tracking), shown with a load test | ✅ scaled from 1 to 3 tasks under load, throughput about 29 → 60 → 89 req/s with 2 errors in 32,800 requests. The first run was invalid (the load generator stalled, not the service) and is kept for transparency | [load test output](docs/evidence/m5-load-test.txt), [3 tasks running](docs/evidence/m5-ecs-cluster-3-tasks.png), [task creation times](docs/evidence/m5-ecs-tasks-created-times.png) |
| Automatic rollback via ECS deployment circuit breaker | ✅ a broken release was stopped and the service returned to the last good revision, while the previous deployment stayed at 3 running tasks | [script output](docs/evidence/m5-rollback-output.txt), [ECS events](docs/evidence/m5-rollback-events.png) |
| HTTPS (needs a domain and ACM certificate) | ⬜ optional | |
| User authentication | ❌ out of scope for v1 | |
| Multi-AZ database, cross-region backups | 📐 design only | |

## Evidence

Every ✅ above links to a file in [`docs/evidence/`](docs/evidence/). The main ones are shown here and are added as each milestone is completed.

**M1: the Compose stack answers requests, and CI is green**

<img src="docs/evidence/m1-local-curl.png" width="720" alt="curl returns ready from /readyz and a reply from POST /chat">

<img src="docs/evidence/m1-ci-green.png" width="720" alt="GitHub Actions run for the M1 commit passing in 37 seconds">

**M3: deployed to AWS with Terraform (ap-southeast-2)**

The terminal output of the apply, the database migration task and the smoke test through the load balancer is in [`m3-deploy-output.txt`](docs/evidence/m3-deploy-output.txt). `/readyz` returning `ready` means the container reached PostgreSQL using credentials injected from Secrets Manager.

<img src="docs/evidence/m3-ecs-service.png" width="720" alt="ECS cluster chat-dev with the app service, 1 of 1 tasks running">

<img src="docs/evidence/m3-target-group-healthy.png" width="720" alt="ALB target group with one healthy target on port 8000">

<img src="docs/evidence/m3-vpc-resource-map.png" width="720" alt="VPC with public and private subnets in two Availability Zones, route tables, internet gateway and S3 endpoint">

<img src="docs/evidence/m3-rds-instance.png" width="720" alt="RDS PostgreSQL instance chat-dev-db available, db.t4g.micro">

<img src="docs/evidence/m3-dashboard-top.png" width="720" alt="CloudWatch dashboard with ALB request count, p95 latency, healthy targets and ECS CPU">

<img src="docs/evidence/m3-s3-upload.png" width="720" alt="A file uploaded through the API and stored in S3 under uploads/">

**M4: deployed by GitHub Actions through OIDC**

The workflow assumes a role that only this repository's `main` branch can assume, builds and pushes the image, runs the migration, rolls the service over, checks the targets and smoke tests the load balancer, then removes the runner's temporary firewall rule. The log is in [`m4-deploy-pipeline.txt`](docs/evidence/m4-deploy-pipeline.txt), together with the two failed runs that came first.

**M5: scaling out under load, and rolling back a bad release**

[`m5-load-test.txt`](docs/evidence/m5-load-test.txt) holds the load test output: one task saturates at about 29 requests per second, a second task roughly doubles that and a third lifts it to about 89, with 2 errors in 32,800 requests.

<img src="docs/evidence/m5-ecs-cluster-3-tasks.png" width="720" alt="ECS cluster chat-dev with the app service at 3 of 3 tasks running">

<img src="docs/evidence/m5-ecs-tasks-created-times.png" width="720" alt="Three running tasks created 19, 10 and 4 minutes earlier: the first by the release, the other two by autoscaling">

For the rollback, a deliberately broken revision (the container exits at once) was rolled out. ECS marked the deployment failed and went back to the last good revision; the previous deployment stayed at 3 running tasks throughout. Output: [`m5-rollback-output.txt`](docs/evidence/m5-rollback-output.txt).

<img src="docs/evidence/m5-rollback-events.png" width="720" alt="ECS service events: deployment failed because tasks failed to start, then rolling back to the previous deployment">

More captures (alarms, dashboard database panels) are listed in [`docs/evidence/`](docs/evidence/).

## What went wrong, and what changed

The failures taught more than the clean runs, so they are recorded here.

<img src="docs/images/runs-compared.png" width="860" alt="Two charts of requests per second: run 1 stalls for minutes between bursts, run 2 is steady and rises as tasks join">

- **Region.** A new AWS account sits in a managed organization whose policy allows one home region. Creating resources in another region failed with an explicit deny, so everything defaults to `ap-southeast-2`. Scripts now read the region from Terraform instead of trusting a shell variable.
- **OIDC trust.** The first pipeline runs were rejected because GitHub's token subject carries numeric owner and repository IDs, not just names. The trust policy now pins those IDs.
- **Load test.** The first run stalled in five-minute cycles while the service sat idle: opening a new connection per request most likely exhausted the load generator's source ports (inferred from the CloudWatch numbers). Reusing connections fixed it.
- **Health check (a precaution, not an observed failure).** `/healthz` is now `async`, so a flood of `/chat` requests cannot queue the load balancer's check behind them and get a healthy task replaced.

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
│   └── terraform/      # modules: network, ecr, alb, ecs, rds, s3, iam, github_oidc, monitoring
├── scripts/
│   ├── build_and_push.sh   # build the image and push it to ECR
│   ├── run_migration.sh    # run the migration as a one-off ECS task
│   ├── smoke_test.sh       # /healthz, /readyz and /chat through the ALB
│   ├── deploy_release.sh   # register revisions, migrate, roll out, verify (used by deploy.yml)
│   ├── lib_ecs.sh          # shared helpers for the release and demo scripts
│   ├── load_test.py        # sustained load to trigger autoscaling, prints progress
│   ├── render_readme_assets.py  # redraws docs/images from docs/evidence (needs matplotlib)
│   └── demo_rollback.sh    # roll out a broken release and watch ECS roll it back
├── .github/workflows/
│   ├── ci.yml          # lint, tests on PostgreSQL, Docker build, terraform fmt and validate, shellcheck, actionlint
│   └── deploy.yml      # main: OIDC, build, push, migrate, roll out, smoke test
├── docs/
│   ├── images/         # banner and charts, drawn from the evidence by scripts/render_readme_assets.py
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
| M3 ✅ | Everything in Terraform | `terraform apply` builds it and the smoke test passes. Destroy is confirmed separately in the status table |
| M4 ✅ | CI/CD with OIDC and migrations | A push to main updates the running service with no manual step |
| M5 ✅ | Observability and reliability. Dashboard and alarms, autoscaling under load and a demonstrated rollback are done. Alarm firing was not exercised | Dashboard, alarms, health checks, autoscaling under load, a demonstrated rollback |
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

The ALB, Fargate tasks and RDS instance are billed while they exist. The environment is created for testing and demos and removed afterwards with `terraform destroy`. Both deployments were destroyed after use (see the status table). Real cost figures from Cost Explorer will be added in M7.
