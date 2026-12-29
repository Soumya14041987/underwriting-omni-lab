variable "role_name" {
  type = string
}

variable "region" {
  type = string
}

variable "account_id" {
  type = string
}

variable "model_id" {
  type = string
}

variable "lambda_arns" {
  type = list(string)
}

variable "ecr_repository_arn" {
  type = string
}

variable "prompt_prefix" {
  type    = string
  default = "/underwriting/prompts"
}

