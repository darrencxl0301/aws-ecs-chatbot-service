#!/usr/bin/env bash
# Build the application image and push it to the ECR repository created by Terraform.
# Usage: scripts/build_and_push.sh [tag]    (default tag: short git SHA)
# Needs: docker, aws CLI with working credentials, and `terraform apply -target=module.ecr` done.
set -euo pipefail

cd "$(dirname "$0")/.."
TF_DIR=infrastructure/terraform

REPO_URL="$(terraform -chdir="$TF_DIR" output -raw ecr_repository_url)"
REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-ap-southeast-1}}"
TAG="${1:-$(git rev-parse --short HEAD)}"
REGISTRY="${REPO_URL%%/*}"

echo "==> Logging in to ${REGISTRY}"
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REGISTRY"

echo "==> Building ${REPO_URL}:${TAG} (linux/amd64, the architecture the task definition uses)"
docker build --platform linux/amd64 -t "${REPO_URL}:${TAG}" .

echo "==> Pushing"
docker push "${REPO_URL}:${TAG}"

echo
echo "Pushed ${REPO_URL}:${TAG}"
echo "Next: set   image_tag = \"${TAG}\"   in ${TF_DIR}/terraform.tfvars, then run terraform apply."
