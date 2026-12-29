# Links the Kubernetes ServiceAccount (`kagent/underwriting-agent`) to the
# existing IAM role (`underwriting-agent`) via EKS Pod Identity.
resource "aws_eks_pod_identity_association" "agent" {
  cluster_name    = var.cluster_name
  namespace       = var.namespace
  service_account = var.service_account_name
  role_arn        = var.agent_role_arn
}

resource "kubernetes_service_account_v1" "agent" {
  metadata {
    name      = var.service_account_name
    namespace = var.namespace
  }
}

resource "kubernetes_manifest" "agent" {
  manifest = {
    apiVersion = "kagent.dev/v1alpha2"
    kind       = "Agent"
    metadata = {
      name      = var.service_account_name
      namespace = var.namespace
    }
    spec = {
      type        = "BYO"
      description = "Recommends approve, refer or decline for a loan application."
      byo = {
        deployment = {
          image              = var.agent_image
          imagePullPolicy    = "Always"
          serviceAccountName = var.service_account_name
          env = [
            { name = "SERVE", value = "a2a" },
            { name = "AWS_REGION", value = var.region },
            { name = "AWS_DEFAULT_REGION", value = var.region },
            { name = "AGENT_OBSERVABILITY_ENABLED", value = "true" },
            { name = "OTEL_PYTHON_DISTRO", value = "aws_distro" },
            { name = "OTEL_PYTHON_CONFIGURATOR", value = "aws_configurator" },
            { name = "OTEL_TRACES_EXPORTER", value = "otlp" },
            { name = "OTEL_METRICS_EXPORTER", value = "none" },
            { name = "OTEL_LOGS_EXPORTER", value = "none" },
            { name = "OTEL_EXPORTER_OTLP_PROTOCOL", value = "http/protobuf" },
            { name = "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", value = "https://xray.${var.region}.amazonaws.com/v1/traces" },
            { name = "OTEL_RESOURCE_ATTRIBUTES", value = "service.name=underwriting-agent-eks,deployment.environment.name=dev" },
          ]
        }
      }
    }
  }

  depends_on = [
    aws_eks_pod_identity_association.agent,
    kubernetes_service_account_v1.agent,
  ]
}

