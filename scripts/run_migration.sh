#!/usr/bin/env bash
# Run the one-off database migration task (alembic upgrade head) on ECS Fargate and wait for it.
# Exits non-zero if the task fails, so a pipeline can stop before changing the running service.
set -euo pipefail

cd "$(dirname "$0")/.."
TF_DIR=infrastructure/terraform
out() { terraform -chdir="$TF_DIR" output -raw "$1"; }

REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-ap-southeast-1}}"
CLUSTER="$(out ecs_cluster_name)"
TASK_DEF="$(out migrate_task_definition)"
SG="$(out ecs_security_group_id)"
SUBNETS="$(terraform -chdir="$TF_DIR" output -json public_subnet_ids | python3 -c 'import json,sys; print(",".join(json.load(sys.stdin)))')"

echo "==> Starting migration task (${TASK_DEF}) on cluster ${CLUSTER}"
TASK_ARN="$(aws ecs run-task \
  --region "$REGION" \
  --cluster "$CLUSTER" \
  --launch-type FARGATE \
  --task-definition "$TASK_DEF" \
  --network-configuration "awsvpcConfiguration={subnets=[${SUBNETS}],securityGroups=[${SG}],assignPublicIp=ENABLED}" \
  --query 'tasks[0].taskArn' --output text)"

if [[ -z "$TASK_ARN" || "$TASK_ARN" == "None" ]]; then
  echo "run-task did not start a task" >&2
  exit 1
fi
echo "    $TASK_ARN"

echo "==> Waiting for the task to stop (this takes about a minute)"
aws ecs wait tasks-stopped --region "$REGION" --cluster "$CLUSTER" --tasks "$TASK_ARN"

EXIT_CODE="$(aws ecs describe-tasks --region "$REGION" --cluster "$CLUSTER" --tasks "$TASK_ARN" \
  --query 'tasks[0].containers[0].exitCode' --output text)"
REASON="$(aws ecs describe-tasks --region "$REGION" --cluster "$CLUSTER" --tasks "$TASK_ARN" \
  --query 'tasks[0].stoppedReason' --output text)"

TASK_ID="${TASK_ARN##*/}"
LOG_GROUP="$(out log_group_name)"
echo "==> Migration log (${LOG_GROUP}, stream migrate/migrate/${TASK_ID})"
aws logs get-log-events --region "$REGION" --log-group-name "$LOG_GROUP" \
  --log-stream-name "migrate/migrate/${TASK_ID}" --query 'events[].message' --output text || true

if [[ "$EXIT_CODE" != "0" ]]; then
  echo "Migration FAILED (exit code ${EXIT_CODE}; ${REASON})" >&2
  exit 1
fi
echo "Migration finished successfully."
