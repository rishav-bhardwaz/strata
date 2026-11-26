variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "image_tag" {
  type        = string
  default     = null
  description = "Tag pushed to the strata ECR repo. Leave null on the first apply (no image yet)."
}

variable "schedule_enabled" {
  type    = bool
  default = false
}

variable "subnet_ids" {
  type    = list(string)
  default = []
}

variable "security_group_ids" {
  type    = list(string)
  default = []
}
