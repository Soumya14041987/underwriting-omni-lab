output "cluster_name" {
  value = module.eks.cluster_name
}

output "cluster_endpoint" {
  value = module.eks.cluster_endpoint
}

output "kubeconfig_command" {
  value = "aws eks update-kubeconfig --region ${var.region} --name ${module.eks.cluster_name}"
}

output "pod_identity_association_id" {
  value = try(module.agent[0].pod_identity_association_id, null)
}

output "ui_port_forward_command" {
  value = "kubectl port-forward -n ${module.kagent.namespace} svc/kagent-ui 8082:8080"
}

output "controller_port_forward_command" {
  value = "kubectl port-forward -n ${module.kagent.namespace} svc/kagent-controller 8083:8083"
}

