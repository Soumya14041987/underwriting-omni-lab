variable "v1_file" {
  type = string
}

variable "v2_file" {
  type = string
}

variable "active_prompt" {
  type    = string
  default = "v1"
}

variable "parameter_prefix" {
  type    = string
  default = "/underwriting/prompts"
}

