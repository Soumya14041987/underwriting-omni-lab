variable "cluster_name" {
  type = string
}

variable "region" {
  type = string
}

variable "agent_role_arn" {
  type = string
}

variable "agent_image" {
  type = string
}

variable "namespace" {
  type    = string
  default = "kagent"
}

variable "service_account_name" {
  type    = string
  default = "underwriting-agent"
}

