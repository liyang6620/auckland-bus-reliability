output "region_contract" {
  value = {
    workload = "us-east-2"
    billing  = "us-east-1"
  }
}

output "production_schedules_enabled" {
  value = var.enable_production_schedules
}

output "cloudfront_domain_name" {
  value = aws_cloudfront_distribution.site.domain_name
}

output "parameters_to_seed" {
  value = [
    aws_ssm_parameter.at_api_key.name,
    aws_ssm_parameter.databricks_client_id.name,
    aws_ssm_parameter.databricks_client_secret.name,
  ]
}
