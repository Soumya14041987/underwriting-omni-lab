terraform {
  required_version = ">= 1.5"
  required_providers {
    aws     = { source = "hashicorp/aws", version = "~> 6.0" }
    archive = { source = "hashicorp/archive", version = "~> 2.0" }
  }
}

provider "aws" {
  region = var.region
  default_tags { tags = { project = "underwriting-omni-lab" } }
}

data "aws_caller_identity" "current" {}

locals {
  name = "underwriting-agent"
}

# Step 2: Credit bureau and rating rules Lambda functions + execution role
module "lambdas" {
  source             = "./modules/lambdas"
  bureau_source_file = "${path.module}/../lambdas/bureau/handler.py"
  rating_source_file = "${path.module}/../lambdas/rating/handler.py"
  fault_mode         = var.fault_mode
}

# Step 3: Prompt versions and active pointer in SSM Parameter Store
module "prompts" {
  source        = "./modules/prompts"
  v1_file       = "${path.module}/../prompts/v1.txt"
  v2_file       = "${path.module}/../prompts/v2.txt"
  active_prompt = var.active_prompt
}

# Step 4: Private ECR repository for the arm64 agent container image
module "ecr" {
  source          = "./modules/ecr"
  repository_name = local.name
}

# Step 5: Shared IAM role & scoped inline policy (AgentCore Runtime + EKS Pod Identity)
module "agent_iam" {
  source             = "./modules/agent_iam"
  role_name          = local.name
  region             = var.region
  account_id         = data.aws_caller_identity.current.account_id
  model_id           = var.model_id
  lambda_arns        = module.lambdas.function_arns
  ecr_repository_arn = module.ecr.repository_arn
}

# Step 7: Amazon Bedrock AgentCore Runtime (enable after pushing image to ECR in Step 6)
module "agentcore_runtime" {
  count      = var.deploy_runtime ? 1 : 0
  source     = "./modules/agentcore_runtime"
  role_arn   = module.agent_iam.role_arn
  image_uri  = "${module.ecr.repository_url}:latest"
  model_id   = var.model_id
  depends_on = [module.agent_iam]
}

# Step 10 (optional): Pod Identity association if EKS cluster already exists
resource "aws_eks_pod_identity_association" "agent" {
  count           = var.eks_cluster_name == "" ? 0 : 1
  cluster_name    = var.eks_cluster_name
  namespace       = "kagent"
  service_account = "underwriting-agent"
  role_arn        = module.agent_iam.role_arn
}
