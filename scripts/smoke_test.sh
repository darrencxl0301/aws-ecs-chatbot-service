#!/usr/bin/env bash
# Smoke test the deployed service through the load balancer.
# Usage: scripts/smoke_test.sh [base-url]    (default: the ALB address from Terraform outputs)
set -euo pipefail

cd "$(dirname "$0")/.."
BASE="${1:-http://$(terraform -chdir=infrastructure/terraform output -raw alb_dns_name)}"

echo "==> GET ${BASE}/healthz (liveness: process is up)"
curl -fsS --max-time 10 --retry 6 --retry-delay 5 "${BASE}/healthz"; echo

echo "==> GET ${BASE}/readyz (readiness: the app can reach PostgreSQL)"
curl -fsS --max-time 10 --retry 6 --retry-delay 5 "${BASE}/readyz"; echo

echo "==> POST ${BASE}/chat (mock provider, no external API cost)"
curl -fsS --max-time 20 --retry 3 --retry-delay 5 -X POST "${BASE}/chat" \
  -H 'Content-Type: application/json' \
  -d '{"message": "hello from the smoke test"}'; echo

echo "Smoke test passed."
