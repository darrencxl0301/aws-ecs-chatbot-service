# Evidence

Screenshots and logs that back the ✅ rows in the main README. Each file is named after the milestone it proves.

| File | Shows | Milestone |
|---|---|---|
| `m1-local-curl.png` | `/readyz` returns ready and `POST /chat` returns a reply, from the Compose stack | M1 |
| `m1-ci-green.png` | GitHub Actions run for the M1 commit passing (tests on PostgreSQL, migration check, Docker build) | M1 |
| `m1-compose-logs.png` | Structured JSON request logs from the running container | M1 |
| `m3-deploy-output.txt` | `terraform apply` summary, the migration task log, the smoke test through the ALB and the `terraform destroy` result (account ID masked) | M3 |
| `m3-ecs-service.png` | ECS cluster with the `app` service, 1 of 1 tasks running | M3 |
| `m3-target-group-healthy.png` | ALB target group with 1 healthy target on port 8000 | M3 |
| `m3-vpc-resource-map.png` | VPC across two AZs with public and private subnets, route tables, internet gateway and S3 endpoint | M3 |
| `m3-rds-instance.png` | RDS PostgreSQL instance available, master credentials managed in Secrets Manager (ARN masked) | M3 |
| `m3-s3-upload.png` | A file uploaded through the API, stored under `uploads/` using the task role | M3 |
| `m3-dashboard-top.png`, `m3-dashboard-bottom.png` | CloudWatch dashboard with ALB, ECS and RDS panels showing traffic from the smoke and load runs | M3 |
| `m3-cloudwatch-alarms.png` | The 7 alarms in OK state | M3 |
| `m4-deploy-pipeline.txt` | The OIDC deploy run (steps, release script, smoke test) and the earlier trust-policy failure with the token claims | M4 |
| `m5-load-test.txt` | Two load test runs: the invalid first one with the CloudWatch evidence, and the valid second one showing throughput rising as tasks are added | M5 |
| `m5-ecs-cluster-3-tasks.png` | ECS cluster with the `app` service at 3 of 3 tasks running after the load test (account ID masked) | M5 |
| `m5-ecs-tasks-created-times.png` | The three tasks and when each was created (first by the release, two by autoscaling) | M5 |
| `m5-rollback-output.txt` | Output of the rollback demo: failed deployment, automatic rollback and the ECS events | M5 |
| `m5-rollback-events.png` | The same events in the ECS console | M5 |
| `m5-destroy-output.txt` | `terraform destroy` result after the second session (the first is in `m3-deploy-output.txt`) | M5 |

## Rules for adding evidence

- **Mask before committing:** AWS account IDs, ARNs that contain them, email addresses, access keys, tokens and anything in a URL query string. A public repository is permanent.
- Prefer a tight crop that shows the proof (the status, the output, the timestamp) over a full-screen capture.
- Keep file names lowercase with hyphens and the milestone prefix, for example `m2-alb-response.png`.
- Pair a screenshot with the matching row in the README status table, and write what it proves in one sentence in the table above.
- Raw command output (for example `terraform apply` or an `EXPLAIN ANALYZE` plan) can be added as a `.txt` file next to the screenshot.
