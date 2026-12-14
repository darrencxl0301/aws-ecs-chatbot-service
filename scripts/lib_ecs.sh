#!/usr/bin/env bash
# Shared helpers for the release and demo scripts. Source this file; do not run it.
# Settings come from the environment and default to the Terraform defaults.

NAME="${NAME:-chat-dev}"
CLUSTER="${CLUSTER:-$NAME}"
SERVICE="${SERVICE:-app}"
# Region: AWS_REGION (set by GitHub Actions) wins, then the region Terraform deployed to, then a
# region that happens to be exported in the shell. A stale AWS_DEFAULT_REGION in the terminal must
# not send the calls to another region (an account restricted to its home region answers
# AccessDenied there).
if [[ -z "${AWS_REGION:-}" ]]; then
  AWS_REGION="$(terraform -chdir="$(dirname "${BASH_SOURCE[0]}")/../infrastructure/terraform" \
    output -raw region 2>/dev/null || true)"
fi
AWS_DEFAULT_REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-ap-southeast-2}}"
export AWS_DEFAULT_REGION

# register_revision FAMILY IMAGE [COMMAND_JSON]
# Copies the latest revision of FAMILY, optionally swaps the image (IMAGE may be "" to keep it)
# and the container command, registers the result and prints the new task definition ARN.
register_revision() {
  local family="$1" image="$2" command_json="${3:-null}" tmp
  tmp="$(mktemp)"
  aws ecs describe-task-definition --task-definition "$family" --query taskDefinition --output json |
    jq --arg image "$image" --argjson command "$command_json" '
      {family, taskRoleArn, executionRoleArn, networkMode, containerDefinitions, volumes,
       placementConstraints, requiresCompatibilities, cpu, memory, runtimePlatform}
      | with_entries(select(.value != null))
      | if $image != "" then .containerDefinitions[0].image = $image else . end
      | if $command != null then .containerDefinitions[0].command = $command else . end
    ' >"$tmp"
  aws ecs register-task-definition --cli-input-json "file://$tmp" \
    --query taskDefinition.taskDefinitionArn --output text
  rm -f "$tmp"
}

# The network settings the running service uses, in the shape run-task expects.
service_network_config() {
  aws ecs describe-services --cluster "$CLUSTER" --services "$SERVICE" \
    --query 'services[0].networkConfiguration' --output json
}

service_task_definition() {
  aws ecs describe-services --cluster "$CLUSTER" --services "$SERVICE" \
    --query 'services[0].taskDefinition' --output text
}

print_service_events() {
  aws ecs describe-services --cluster "$CLUSTER" --services "$SERVICE" \
    --query 'services[0].events[:8].[createdAt,message]' --output text || true
}

alb_dns_name() {
  aws elbv2 describe-load-balancers --names "${NAME}-alb" \
    --query 'LoadBalancers[0].DNSName' --output text
}

# run_migration TASK_DEFINITION_ARN
# Runs the one-off migration task with the service's own network settings, waits for it,
# prints its log and returns non-zero if it did not exit with code 0.
run_migration() {
  local td="$1" task_arn exit_code reason task_id
  task_arn="$(aws ecs run-task --cluster "$CLUSTER" --launch-type FARGATE \
    --task-definition "$td" --network-configuration "$(service_network_config)" \
    --query 'tasks[0].taskArn' --output text)"
  if [[ -z "$task_arn" || "$task_arn" == "None" ]]; then
    echo "run-task did not start a task" >&2
    return 1
  fi
  echo "    $task_arn"
  aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$task_arn"

  exit_code="$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$task_arn" \
    --query 'tasks[0].containers[0].exitCode' --output text)"
  reason="$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$task_arn" \
    --query 'tasks[0].stoppedReason' --output text)"
  task_id="${task_arn##*/}"
  echo "    log stream migrate/migrate/${task_id}:"
  aws logs get-log-events --log-group-name "/ecs/${NAME}" \
    --log-stream-name "migrate/migrate/${task_id}" \
    --query 'events[].message' --output text || true

  if [[ "$exit_code" != "0" ]]; then
    echo "Migration FAILED (exit code ${exit_code}; ${reason})" >&2
    return 1
  fi
}

# rollout TASK_DEFINITION_ARN
# Points the service at the new revision and waits. If the deployment circuit breaker rolled
# the release back, the service ends up on the old revision and this returns non-zero.
rollout() {
  local td="$1" current
  aws ecs update-service --cluster "$CLUSTER" --service "$SERVICE" \
    --task-definition "$td" --query 'service.taskDefinition' --output text >/dev/null
  if ! aws ecs wait services-stable --cluster "$CLUSTER" --services "$SERVICE"; then
    echo "The service did not become stable in time. Recent events:" >&2
    print_service_events >&2
    return 1
  fi
  current="$(service_task_definition)"
  if [[ "$current" != "$td" ]]; then
    echo "The release was rolled back to ${current}. Recent events:" >&2
    print_service_events >&2
    return 1
  fi
}

# Waits until every registered target of the service reports healthy.
targets_healthy() {
  local tg i
  tg="$(aws elbv2 describe-target-groups --names "${NAME}-tg" \
    --query 'TargetGroups[0].TargetGroupArn' --output text)"
  for i in $(seq 1 20); do
    if aws elbv2 describe-target-health --target-group-arn "$tg" \
      --query 'TargetHealthDescriptions[].TargetHealth.State' --output json |
      jq -e 'length > 0 and all(. == "healthy")' >/dev/null; then
      echo "    all targets healthy"
      return 0
    fi
    echo "    waiting for targets to become healthy (${i}/20)"
    sleep 10
  done
  echo "Targets did not become healthy" >&2
  return 1
}
