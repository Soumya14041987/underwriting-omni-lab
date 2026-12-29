output "parameter_arns" {
  value = merge(
    { for k, p in aws_ssm_parameter.prompt : k => p.arn },
    { active = aws_ssm_parameter.active.arn },
  )
}

