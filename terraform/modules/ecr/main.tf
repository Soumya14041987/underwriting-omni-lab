resource "aws_ecr_repository" "agent" {
  name                 = var.repository_name
  image_tag_mutability = "MUTABLE"
  force_delete         = true # lab only: lets terraform destroy remove pushed images

  image_scanning_configuration {
    scan_on_push = true
  }
}

