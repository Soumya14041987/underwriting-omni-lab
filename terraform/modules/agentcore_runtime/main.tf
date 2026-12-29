resource "aws_bedrockagentcore_agent_runtime" "agent" {
  agent_runtime_name = var.runtime_name
  role_arn           = var.role_arn

  agent_runtime_artifact {
    container_configuration {
      container_uri = var.image_uri
    }
  }

  network_configuration {
    network_mode = "PUBLIC"
  }

  environment_variables = {
    BEDROCK_MODEL_ID                                   = var.model_id
    OTEL_RESOURCE_ATTRIBUTES                           = "service.name=underwriting-agent,deployment.environment.name=dev"
    OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT = "true"
  }
}

