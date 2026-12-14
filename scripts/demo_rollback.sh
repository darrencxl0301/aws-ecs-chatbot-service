#!/usr/bin/env bash
# Demonstrate the ECS deployment circuit breaker: roll out a deliberately broken task
# definition (the container exits at once), then watch ECS stop the release and go back to the
# last good revision. The previous task keeps serving traffic the whole time.
# Takes roughly 5 to 10 minutes. Take a screenshot of ECS -> service -> Events afterwards.
set -euo pipefail

cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib_ecs.sh
source scripts/lib_ecs.sh

GOOD_TD="$(service_task_definition)"
echo "==> Current (good) task definition: ${GOOD_TD}"

echo "==> Registering a broken revision: same image, but the container exits with an error"
BAD_TD="$(register_revision "${NAME}-app" "" '["python","-c","import sys; sys.exit(1)"]')"
echo "    ${BAD_TD}"

echo "==> Rolling it out"
aws ecs update-service --cluster "$CLUSTER" --service "$SERVICE" \
  --task-definition "$BAD_TD" --query 'service.taskDefinition' --output text >/dev/null

DEADLINE=$((SECONDS + 1200))
while ((SECONDS < DEADLINE)); do
  CURRENT="$(service_task_definition)"
  STATE="$(aws ecs describe-services --cluster "$CLUSTER" --services "$SERVICE" \
    --query 'services[0].deployments[].[status,rolloutState,runningCount,failedTasks]' --output text | tr '\n' ' ')"
  echo "    $(date +%T)  deployments (status, rollout, running, failed): ${STATE}"
  if [[ "$CURRENT" == "$GOOD_TD" ]]; then
    echo "==> Rolled back automatically to ${GOOD_TD}"
    echo "==> Recent service events (the evidence):"
    print_service_events
    exit 0
  fi
  sleep 15
done

echo "The circuit breaker did not roll back in 20 minutes. Restoring the good revision by hand." >&2
aws ecs update-service --cluster "$CLUSTER" --service "$SERVICE" \
  --task-definition "$GOOD_TD" --query 'service.taskDefinition' --output text >/dev/null
exit 1
