locals {
  sources = {
    bureau = var.bureau_source_file
    rating = var.rating_source_file
  }
}

data "archive_file" "lambda" {
  for_each    = local.sources
  type        = "zip"
  source_file = each.value
  output_path = "${path.root}/build/${each.key}.zip"
}

resource "aws_iam_role" "lambda" {
  name = "underwriting-lambda"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda" {
  for_each   = toset(["service-role/AWSLambdaBasicExecutionRole", "AWSXRayDaemonWriteAccess"])
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/${each.key}"
}

resource "aws_cloudwatch_log_group" "lambda" {
  for_each          = local.sources
  name              = "/aws/lambda/underwriting-${each.key}"
  retention_in_days = 14
}

resource "aws_lambda_function" "tool" {
  for_each         = local.sources
  function_name    = "underwriting-${each.key}"
  role             = aws_iam_role.lambda.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "handler.lambda_handler"
  timeout          = 15
  filename         = data.archive_file.lambda[each.key].output_path
  source_code_hash = data.archive_file.lambda[each.key].output_base64sha256

  tracing_config {
    mode = "Active"
  }

  environment {
    variables = each.key == "bureau" ? { FAULT_MODE = var.fault_mode } : { FAULT_MODE = "" }
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda,
    aws_iam_role_policy_attachment.lambda,
  ]
}

