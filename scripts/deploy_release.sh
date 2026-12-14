#!/usr/bin/env bash
# Release an image that is already in ECR: register new task definition revisions, run the
# database migration, roll the service over, and wait until the targets are healthy.
# Used by .github/workflows/deploy.yml and works the same from a terminal.
#
#   IMAGE=<registry>/chat-dev:<tag> scripts/deploy_release.sh
#
# The migration runs BEFORE the service changes, so a migration must stay compatible with the
# version that is still running (add first, remove later). A rollback does not undo the schema.
set -euo pipefail

cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib_ecs.sh
source scripts/lib_ecs.sh

: "${IMAGE:?Set IMAGE to the full image reference, for example <registry>/chat-dev:<tag>}"

echo "==> [1/5] Registering task definition revisions for ${IMAGE}"
APP_TD="$(register_revision "${NAME}-app" "$IMAGE")"
MIGRATE_TD="$(register_revision "${NAME}-migrate" "$IMAGE")"
echo "    app:     ${APP_TD}"
echo "    migrate: ${MIGRATE_TD}"

echo "==> [2/5] Running database migrations"
run_migration "$MIGRATE_TD"

echo "==> [3/5] Rolling the service over (circuit breaker rolls back a bad release)"
rollout "$APP_TD"

echo "==> [4/5] Checking the load balancer targets"
targets_healthy

echo "==> [5/5] Release complete: ${IMAGE}"
