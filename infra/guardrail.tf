resource "aws_sns_topic" "stop" {
  name = "${var.name_prefix}-budget-stop"
}

data "aws_iam_policy_document" "stop_topic" {
  statement {
    sid       = "AllowAwsBudgetsPublish"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.stop.arn]
    principals {
      type        = "Service"
      identifiers = ["budgets.amazonaws.com"]
    }
  }
}

resource "aws_sns_topic_policy" "stop" {
  arn    = aws_sns_topic.stop.arn
  policy = data.aws_iam_policy_document.stop_topic.json
}

resource "aws_sns_topic_subscription" "stop_email" {
  topic_arn = aws_sns_topic.stop.arn
  protocol  = "email"
  endpoint  = var.owner_notification_email
}

resource "aws_iam_role" "shutdown" {
  name               = "${var.name_prefix}-shutdown"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy" "shutdown" {
  name = "${var.name_prefix}-shutdown"
  role = aws_iam_role.shutdown.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["lambda:GetFunctionConcurrency", "lambda:PutFunctionConcurrency"]
        Resource = [aws_lambda_function.collector.arn, aws_lambda_function.publisher.arn]
      },
      {
        Effect   = "Allow"
        Action   = ["scheduler:GetSchedule", "scheduler:UpdateSchedule"]
        Resource = [aws_scheduler_schedule.collector.arn, aws_scheduler_schedule.publisher.arn]
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.shutdown.arn}:*"
      }
    ]
  })
}

resource "aws_lambda_function" "shutdown" {
  function_name    = "${var.name_prefix}-shutdown"
  role             = aws_iam_role.shutdown.arn
  handler          = "shutdown.handler"
  runtime          = "python3.12"
  filename         = data.archive_file.shutdown.output_path
  source_code_hash = data.archive_file.shutdown.output_base64sha256
  memory_size      = 128
  timeout          = 30
  environment {
    variables = {
      TARGET_FUNCTIONS = join(",", [aws_lambda_function.collector.function_name, aws_lambda_function.publisher.function_name])
      TARGET_SCHEDULES = join(",", [aws_scheduler_schedule.collector.name, aws_scheduler_schedule.publisher.name])
      SCHEDULE_GROUP   = aws_scheduler_schedule_group.main.name
    }
  }
  depends_on = [aws_cloudwatch_log_group.shutdown]
}

resource "aws_lambda_permission" "sns_shutdown" {
  statement_id  = "AllowProjectBudgetStopTopic"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.shutdown.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.stop.arn
}

resource "aws_sns_topic_subscription" "shutdown" {
  topic_arn = aws_sns_topic.stop.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.shutdown.arn
}

resource "aws_budgets_budget" "project" {
  name         = "${var.name_prefix}-monthly-actual"
  budget_type  = "COST"
  limit_amount = "1"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "TagKeyValue"
    values = [format("user:Project$%s", local.project)]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.owner_notification_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.owner_notification_email]
  }

  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 100
    threshold_type            = "PERCENTAGE"
    notification_type         = "ACTUAL"
    subscriber_sns_topic_arns = [aws_sns_topic.stop.arn]
  }
}

resource "aws_budgets_budget_action" "deny_execution_roles" {
  budget_name        = aws_budgets_budget.project.name
  action_type        = "APPLY_IAM_POLICY"
  approval_model     = "AUTOMATIC"
  notification_type  = "ACTUAL"
  execution_role_arn = aws_iam_role.budget_action.arn

  action_threshold {
    action_threshold_type  = "PERCENTAGE"
    action_threshold_value = 100
  }

  definition {
    iam_action_definition {
      policy_arn = aws_iam_policy.budget_deny_all.arn
      roles      = [aws_iam_role.collector.name, aws_iam_role.publisher.name]
    }
  }

  subscriber {
    address           = aws_sns_topic.stop.arn
    subscription_type = "SNS"
  }
}

resource "aws_sns_topic" "billing_email" {
  provider = aws.billing
  name     = "${var.name_prefix}-account-billing-email"
}

resource "aws_sns_topic_subscription" "billing_email" {
  provider  = aws.billing
  topic_arn = aws_sns_topic.billing_email.arn
  protocol  = "email"
  endpoint  = var.owner_notification_email
}

resource "aws_cloudwatch_metric_alarm" "account_estimated_charges" {
  provider            = aws.billing
  alarm_name          = "${var.name_prefix}-account-estimated-charges-usd5"
  alarm_description   = "Account-wide email-only signal; never invokes the project shutdown Lambda."
  namespace           = "AWS/Billing"
  metric_name         = "EstimatedCharges"
  statistic           = "Maximum"
  period              = 21600
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 5
  treat_missing_data  = "notBreaching"
  dimensions          = { Currency = "USD" }
  alarm_actions       = [aws_sns_topic.billing_email.arn]
}
