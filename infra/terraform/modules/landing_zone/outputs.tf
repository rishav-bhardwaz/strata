output "bucket_name" {
  value = aws_s3_bucket.this.id
}

output "bucket_arn" {
  value = aws_s3_bucket.this.arn
}

output "landing_uri" {
  value       = "s3://${aws_s3_bucket.this.id}"
  description = "Value for STRATA_LANDING_URI / TRAWL_LANDING_URI."
}

output "producer_policy_arn" {
  value = aws_iam_policy.producer.arn
}
