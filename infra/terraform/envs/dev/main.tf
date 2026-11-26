data "aws_caller_identity" "current" {}

locals {
  name_prefix = "strata-dev"
}

module "landing_zone" {
  source        = "../../modules/landing_zone"
  bucket_name   = "${local.name_prefix}-landing-${data.aws_caller_identity.current.account_id}"
  force_destroy = true
}

resource "aws_ecr_repository" "strata" {
  name                 = local.name_prefix
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_secretsmanager_secret" "warehouse" {
  name        = "${local.name_prefix}/warehouse-url"
  description = "{\"url\": \"postgresql://...\"} for the warehouse cycle. Value is set out of band."
}

module "warehouse_cycle" {
  count  = var.image_tag == null ? 0 : 1
  source = "../../modules/warehouse_cycle"

  name_prefix          = local.name_prefix
  image_uri            = "${aws_ecr_repository.strata.repository_url}:${var.image_tag}"
  landing_bucket_name  = module.landing_zone.bucket_name
  landing_bucket_arn   = module.landing_zone.bucket_arn
  warehouse_secret_arn = aws_secretsmanager_secret.warehouse.arn
  schedule_enabled     = var.schedule_enabled
  subnet_ids           = var.subnet_ids
  security_group_ids   = var.security_group_ids
}
