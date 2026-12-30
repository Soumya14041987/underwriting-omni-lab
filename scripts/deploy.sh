#!/usr/bin/env bash
# One-command deployment automation for Underwriting Omni Lab (us-east-1).
# Usage:
#   ./scripts/deploy.sh                # Full serverless + AgentCore Runtime deploy (fresh account)
#   ./scripts/deploy.sh --with-eks     # Also deploy EKS 1.37 + kagent + Pod Identity (terraform/eks)
#   ./scripts/deploy.sh --update-image # Rebuild & push arm64 agent image (safe for Console-created stacks)
#   ./scripts/deploy.sh --destroy      # Tear down Terraform-managed stacks in safe order

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export AWS_REGION="${AWS_REGION:-us-east-1}"
ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
REPO="${ACCOUNT}.dkr.ecr.${AWS_REGION}.amazonaws.com/underwriting-agent"
IMAGE="${REPO}:latest"

WITH_EKS=false
UPDATE_IMAGE=false
DESTROY=false

for arg in "$@"; do
  case "$arg" in
    --with-eks) WITH_EKS=true ;;
    --update-image) UPDATE_IMAGE=true ;;
    --destroy) DESTROY=true ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: $0 [--with-eks | --update-image | --destroy]" >&2
      exit 1
      ;;
  esac
done

push_arm64_image() {
  echo "==> Logging into ECR (${REPO}) and building linux/arm64 image..."
  aws ecr get-login-password --region "$AWS_REGION" \
    | docker login --username AWS --password-stdin "${ACCOUNT}.dkr.ecr.${AWS_REGION}.amazonaws.com"
  docker build --platform linux/arm64 -t "$IMAGE" agent
  docker push "$IMAGE"
}

enable_transaction_search() {
  echo "==> Enabling CloudWatch Transaction Search (CloudWatchLogs) at 100% lab sampling..."
  aws xray update-trace-segment-destination --destination CloudWatchLogs --region "$AWS_REGION" || true
  aws xray update-indexing-rule \
    --name Default \
    --rule '{"Probabilistic":{"DesiredSamplingPercentage":100}}' \
    --region "$AWS_REGION" || true
}

if $DESTROY; then
  echo "==> Destroying Underwriting Omni Lab stacks..."
  if [[ -f terraform/eks/terraform.tfstate ]]; then
    terraform -chdir=terraform/eks apply -auto-approve -var="deploy_agent=false" || true
    if command -v kubectl >/dev/null 2>&1; then
      aws eks update-kubeconfig --region "$AWS_REGION" --name underwriting-lab >/dev/null 2>&1 || true
      kubectl delete pvc --all -n kagent --ignore-not-found >/dev/null 2>&1 || true
    fi
    terraform -chdir=terraform/eks destroy -auto-approve
  fi
  if [[ -f terraform/terraform.tfstate ]]; then
    terraform -chdir=terraform destroy -auto-approve
  fi
  echo "Done. Remember to delete your CloudWatch Omni space and check EC2 Volumes/Snapshots in Console."
  exit 0
fi

if $UPDATE_IMAGE; then
  push_arm64_image
  if command -v kubectl >/dev/null 2>&1 && kubectl get deploy/underwriting-agent -n kagent >/dev/null 2>&1; then
    echo "==> Restarting EKS kagent deployment to pull updated :latest image..."
    kubectl rollout restart deploy/underwriting-agent -n kagent
    kubectl rollout status deploy/underwriting-agent -n kagent
  fi
  echo "Updated image pushed to ${IMAGE}."
  echo "If using AgentCore Runtime in Console, update/save underwriting_agent (or trigger a new version) to pick up :latest."
  exit 0
fi

enable_transaction_search

echo "==> Step 1/4: Provisioning Lambdas, SSM prompts, ECR, and IAM (terraform/)..."
terraform -chdir=terraform init
terraform -chdir=terraform apply -auto-approve -var="deploy_runtime=false"

echo "==> Step 2/4: Building and pushing arm64 container image..."
push_arm64_image

echo "==> Step 3/4: Deploying Amazon Bedrock AgentCore Runtime..."
terraform -chdir=terraform apply -auto-approve -var="deploy_runtime=true"
ARN="$(terraform -chdir=terraform output -raw runtime_arn)"

if $WITH_EKS; then
  echo "==> Step 4/4: Provisioning EKS 1.37 + kagent + Pod Identity (terraform/eks/)..."
  terraform -chdir=terraform/eks init
  terraform -chdir=terraform/eks apply -auto-approve -var="deploy_agent=false"
  aws eks update-kubeconfig --region "$AWS_REGION" --name underwriting-lab
  terraform -chdir=terraform/eks apply -auto-approve -var="deploy_agent=true"
else
  echo "==> Step 4/4: Skipped EKS (pass --with-eks to deploy EKS + kagent too)."
fi

echo
echo "Deployment complete!"
echo "  AgentCore Runtime ARN : ${ARN}"
echo "  Next (1-time portal)  : https://setup.cloudwatch-omni.global.app.aws/ (Region: ${AWS_REGION})"
echo "  Launch POC Web UI     : .venv/bin/python app/server.py --arn \"${ARN}\" --port 8090"
