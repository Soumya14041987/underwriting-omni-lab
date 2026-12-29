locals {
  prompt_files = {
    v1 = var.v1_file
    v2 = var.v2_file
  }
}

resource "aws_ssm_parameter" "prompt" {
  for_each = local.prompt_files
  name     = "${var.parameter_prefix}/${each.key}"
  type     = "String"
  value    = file(each.value)
}

resource "aws_ssm_parameter" "active" {
  name  = "${var.parameter_prefix}/active"
  type  = "String"
  value = var.active_prompt
}

