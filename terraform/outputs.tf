output "ecr_repository_url" {
  value = module.ecr.repository_url
}

output "agent_role_arn" {
  value = module.agent_iam.role_arn
}

output "runtime_arn" {
  value = try(module.agentcore_runtime[0].runtime_arn, null)
}
