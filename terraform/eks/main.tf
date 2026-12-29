# Look up existing resources from Steps 4 & 5 so Terraform does not try to recreate them.
data "aws_iam_role" "agent" {
  name = var.agent_role_name
}

data "aws_ecr_repository" "agent" {
  name = var.ecr_repository_name
}

# Step 9a: VPC, public subnets across 2 AZs, Internet Gateway, and route table.
module "network" {
  source       = "./modules/network"
  cluster_name = var.cluster_name
}

# Step 9b: EKS control plane, IAM roles, Graviton (arm64) node group, and EKS add-ons.
module "eks" {
  source             = "./modules/eks"
  cluster_name       = var.cluster_name
  cluster_version    = var.cluster_version
  subnet_ids         = module.network.subnet_ids
  node_instance_type = var.node_instance_type
  node_desired_size  = var.node_desired_size
  node_min_size      = var.node_min_size
  node_max_size      = var.node_max_size
}

# Step 9c: gp3 EBS StorageClass + kagent CRDs + kagent Helm release.
module "kagent" {
  source             = "./modules/kagent"
  kagent_values_file = "${path.module}/../../k8s/kagent-values.yaml"
  depends_on         = [module.eks]
}

# Step 10: EKS Pod Identity association + ServiceAccount + kagent Agent CRD.
# Enabled in Phase 2 (`-var="deploy_agent=true"`) after kagent CRDs exist.
module "agent" {
  count  = var.deploy_agent ? 1 : 0
  source = "./modules/agent"

  cluster_name   = module.eks.cluster_name
  region         = var.region
  agent_role_arn = data.aws_iam_role.agent.arn
  agent_image    = "${data.aws_ecr_repository.agent.repository_url}:${var.agent_image_tag}"
  namespace      = module.kagent.namespace

  depends_on = [module.kagent]
}

