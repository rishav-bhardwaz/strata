variable "bucket_name" {
  type        = string
  description = "Globally unique bucket name for the landing zone."
}

variable "landing_ia_after_days" {
  type    = number
  default = 30
}

variable "landing_expire_after_days" {
  type        = number
  default     = 400
  description = "Raw is the system of record once loaded; landing objects only need to outlive replays."
}

variable "force_destroy" {
  type    = bool
  default = false
}

variable "tags" {
  type    = map(string)
  default = {}
}
