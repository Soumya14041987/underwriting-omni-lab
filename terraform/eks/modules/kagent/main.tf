resource "kubernetes_storage_class_v1" "gp3" {
  metadata {
    name = "gp3"
  }

  storage_provisioner = "ebs.csi.aws.com"
  volume_binding_mode = "WaitForFirstConsumer"

  parameters = {
    type      = "gp3"
    encrypted = "true"
  }
}

resource "helm_release" "kagent_crds" {
  name             = "kagent-crds"
  repository       = "oci://ghcr.io/kagent-dev/kagent/helm"
  chart            = "kagent-crds"
  version          = var.kagent_version
  namespace        = var.namespace
  create_namespace = true
  wait             = true
}

resource "helm_release" "kagent" {
  name       = "kagent"
  repository = "oci://ghcr.io/kagent-dev/kagent/helm"
  chart      = "kagent"
  version    = var.kagent_version
  namespace  = var.namespace
  values     = [file(var.kagent_values_file)]
  wait       = true

  depends_on = [
    helm_release.kagent_crds,
    kubernetes_storage_class_v1.gp3,
  ]
}

