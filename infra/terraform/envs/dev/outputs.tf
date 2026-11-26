# trawl's Terraform reads these through terraform_remote_state.
output "landing_bucket_name" {
  value = module.landing_zone.bucket_name
}

output "landing_bucket_arn" {
  value = module.landing_zone.bucket_arn
}

output "landing_uri" {
  value = module.landing_zone.landing_uri
}

output "producer_policy_arn" {
  value = module.landing_zone.producer_policy_arn
}

output "ecr_repository_url" {
  value = aws_ecr_repository.strata.repository_url
}
