data "archive_file" "collector" {
  type        = "zip"
  source_dir  = "${path.module}/../collector"
  output_path = "${path.module}/.build/collector.zip"
}

data "archive_file" "publisher" {
  type        = "zip"
  source_dir  = "${path.module}/.build/publisher-package"
  output_path = "${path.module}/.build/publisher.zip"
}

data "archive_file" "shutdown" {
  type        = "zip"
  source_dir  = "${path.module}/../guardrail"
  output_path = "${path.module}/.build/shutdown.zip"
}

resource "aws_cloudwatch_log_group" "collector" {
  name              = "/aws/lambda/${var.name_prefix}-collector"
  retention_in_days = 3
}

resource "aws_cloudwatch_log_group" "publisher" {
  name              = "/aws/lambda/${var.name_prefix}-publisher"
  retention_in_days = 3
}

resource "aws_cloudwatch_log_group" "shutdown" {
  name              = "/aws/lambda/${var.name_prefix}-shutdown"
  retention_in_days = 3
}

resource "aws_lambda_function" "collector" {
  function_name    = "${var.name_prefix}-collector"
  role             = aws_iam_role.collector.arn
  handler          = "collector.handler"
  runtime          = "python3.12"
  filename         = data.archive_file.collector.output_path
  source_code_hash = data.archive_file.collector.output_base64sha256
  memory_size      = 128
  timeout          = 16
  environment {
    variables = {
      RAW_BUCKET           = aws_s3_bucket.raw.id
      AT_API_KEY_PARAMETER = aws_ssm_parameter.at_api_key.name
      AT_REALTIME_URL      = "https://api.at.govt.nz/realtime/legacy/"
    }
  }
  depends_on = [aws_cloudwatch_log_group.collector]
}

resource "aws_lambda_function" "publisher" {
  function_name    = "${var.name_prefix}-publisher"
  role             = aws_iam_role.publisher.arn
  handler          = "publisher.handler"
  runtime          = "python3.12"
  filename         = data.archive_file.publisher.output_path
  source_code_hash = data.archive_file.publisher.output_base64sha256
  memory_size      = 1024
  timeout          = 300
  environment {
    variables = {
      RAW_BUCKET                         = aws_s3_bucket.raw.id
      SITE_BUCKET                        = aws_s3_bucket.site.id
      DATABRICKS_HOST                    = var.databricks_host
      DATABRICKS_CLIENT_ID_PARAMETER     = aws_ssm_parameter.databricks_client_id.name
      DATABRICKS_CLIENT_SECRET_PARAMETER = aws_ssm_parameter.databricks_client_secret.name
      PUBLISH_CURSOR_PARAMETER           = aws_ssm_parameter.event_cursor.name
      DATABRICKS_VOLUME_PATH             = var.databricks_volume_path
      DATABRICKS_VOLUME_LIMIT_BYTES      = tostring(750 * 1024 * 1024)
    }
  }
  depends_on = [aws_cloudwatch_log_group.publisher]
}
