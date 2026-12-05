locals {
  project = "akl-bus-reliability"
  tags = {
    Project   = local.project
    ManagedBy = "terraform"
  }
  schedule_state = var.enable_production_schedules ? "ENABLED" : "DISABLED"
}
