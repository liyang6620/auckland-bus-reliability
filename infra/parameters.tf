resource "aws_ssm_parameter" "at_api_key" {
  name  = "/${var.name_prefix}/at-api-key"
  type  = "SecureString"
  value = "SET_AFTER_APPLY"
  tier  = "Standard"

  lifecycle { ignore_changes = [value] }
}

resource "aws_ssm_parameter" "databricks_client_id" {
  name  = "/${var.name_prefix}/databricks-client-id"
  type  = "SecureString"
  value = "SET_AFTER_APPLY"
  tier  = "Standard"

  lifecycle { ignore_changes = [value] }
}

resource "aws_ssm_parameter" "databricks_client_secret" {
  name  = "/${var.name_prefix}/databricks-client-secret"
  type  = "SecureString"
  value = "SET_AFTER_APPLY"
  tier  = "Standard"

  lifecycle { ignore_changes = [value] }
}

resource "aws_ssm_parameter" "publisher_cursor" {
  name  = "/${var.name_prefix}/publisher-cursor"
  type  = "String"
  value = "not-started"
  tier  = "Standard"

  lifecycle { ignore_changes = [value] }
}

resource "aws_ssm_parameter" "event_cursor" {
  name  = "/${var.name_prefix}/event-cursor"
  type  = "String"
  value = "CUTOVER_REQUIRED"
  tier  = "Standard"

  lifecycle { ignore_changes = [value] }
}
