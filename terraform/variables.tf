variable "region" {
  type    = string
  default = "us-east-1"
}

variable "model_id" {
  type    = string
  default = "global.anthropic.claude-sonnet-4-6"
}

variable "deploy_runtime" {
  description = "Create the AgentCore runtime. Set true only after the image is pushed to ECR."
  type        = bool
  default     = false
}

variable "eks_cluster_name" {
  description = "EKS cluster that gets the pod identity link. Leave empty until the cluster exists."
  type        = string
  default     = ""
}

variable "fault_mode" {
  description = "Bureau fault drill: empty, error, slow or wrong_score."
  type        = string
  default     = ""
  validation {
    condition     = contains(["", "error", "slow", "wrong_score"], var.fault_mode)
    error_message = "Use empty, error, slow or wrong_score."
  }
}

variable "active_prompt" {
  type    = string
  default = "v1"
  validation {
    condition     = contains(["v1", "v2"], var.active_prompt)
    error_message = "Use v1 or v2."
  }
}
