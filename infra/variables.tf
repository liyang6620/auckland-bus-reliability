variable "name_prefix" {
  description = "Project-owned resource prefix."
  type        = string
  default     = "akl-bus-reliability"

  validation {
    condition     = var.name_prefix == "akl-bus-reliability"
    error_message = "The approved isolated resource prefix cannot be changed."
  }
}

variable "enable_production_schedules" {
  description = "Keep false until tag activation, guardrail rehearsal, and apply approval."
  type        = bool
  default     = false
}

variable "owner_notification_email" {
  description = "Owner address supplied only through an ignored tfvars file."
  type        = string
  sensitive   = true
}

variable "databricks_host" {
  description = "Workspace HTTPS origin; no trailing slash."
  type        = string
  sensitive   = true
}

variable "databricks_volume_path" {
  type    = string
  default = "/Volumes/workspace/akl_bus_landing/realtime"
}

