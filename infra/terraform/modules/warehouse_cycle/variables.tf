variable "name_prefix" {
  type = string
}

variable "image_uri" {
  type        = string
  description = "ECR image built from strata's Dockerfile."
}

variable "landing_bucket_name" {
  type = string
}

variable "landing_bucket_arn" {
  type = string
}

variable "warehouse_secret_arn" {
  type        = string
  description = "Secrets Manager secret holding {\"url\": \"postgresql://...\"}."
}

variable "schedule_expression" {
  type    = string
  default = "rate(15 minutes)"
}

variable "schedule_enabled" {
  type        = bool
  default     = false
  description = "Ships disabled: enable after a hand-invoked cycle has succeeded."
}

variable "memory_mb" {
  type    = number
  default = 1024
}

variable "timeout_seconds" {
  type    = number
  default = 600
}

variable "log_retention_days" {
  type    = number
  default = 30
}

variable "subnet_ids" {
  type        = list(string)
  default     = []
  description = "Set when the warehouse database is only reachable inside a VPC."
}

variable "security_group_ids" {
  type    = list(string)
  default = []
}

variable "alarm_topic_arns" {
  type    = list(string)
  default = []
}

variable "tags" {
  type    = map(string)
  default = {}
}
