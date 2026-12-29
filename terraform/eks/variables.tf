variable "region" {
  description = "AWS Region where the EKS cluster and ECR repository live."
  type        = string
  default     = "us-east-1"
}

variable "cluster_name" {
  description = "Name of the Amazon EKS cluster."
  type        = string
  default     = "underwriting-lab"
}

variable "cluster_version" {
  description = "Kubernetes version for the EKS control plane and managed nodes."
  type        = string
  default     = "1.37"
}

variable "node_instance_type" {
  description = "Graviton (arm64) EC2 instance type for the managed node group."
  type        = string
  default     = "t4g.large"
}

variable "node_desired_size" {
  type    = number
  default = 2
}

variable "node_min_size" {
  type    = number
  default = 2
}

variable "node_max_size" {
  type    = number
  default = 3
}

variable "agent_role_name" {
  description = "Existing IAM role created in Step 5 (used by EKS Pod Identity)."
  type        = string
  default     = "underwriting-agent"
}

variable "ecr_repository_name" {
  description = "Existing ECR repository created in Step 4."
  type        = string
  default     = "underwriting-agent"
}

variable "agent_image_tag" {
  description = "Docker image tag pushed to ECR in Step 6."
  type        = string
  default     = "latest"
}

variable "deploy_agent" {
  description = "Step 10 toggle. Keep false for Step 9 (EKS + kagent CRDs); set true for Step 10 (Pod Identity + Agent CRD)."
  type        = bool
  default     = false
}

