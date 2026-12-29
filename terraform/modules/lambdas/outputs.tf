output "function_arns" {
  value = [for fn in aws_lambda_function.tool : fn.arn]
}

output "role_arn" {
  value = aws_iam_role.lambda.arn
}

