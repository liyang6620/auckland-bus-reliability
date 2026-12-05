resource "aws_iam_role" "scheduler" {
  name = "${var.name_prefix}-scheduler"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow", Action = "sts:AssumeRole",
      Principal = { Service = "scheduler.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "scheduler" {
  name = "${var.name_prefix}-scheduler"
  role = aws_iam_role.scheduler.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "lambda:InvokeFunction"
      Resource = [aws_lambda_function.collector.arn, aws_lambda_function.publisher.arn]
    }]
  })
}

resource "aws_scheduler_schedule_group" "main" {
  name = "${var.name_prefix}-schedules"
}

resource "aws_scheduler_schedule" "collector" {
  name                         = "${var.name_prefix}-collect-60s"
  group_name                   = aws_scheduler_schedule_group.main.name
  schedule_expression          = "rate(1 minute)"
  schedule_expression_timezone = "UTC"
  end_date                     = "2026-11-27T10:12:00Z"
  state                        = local.schedule_state

  flexible_time_window { mode = "OFF" }
  target {
    arn      = aws_lambda_function.collector.arn
    role_arn = aws_iam_role.scheduler.arn
    retry_policy {
      maximum_event_age_in_seconds = 60
      maximum_retry_attempts       = 1
    }
  }
}

resource "aws_scheduler_schedule" "publisher" {
  name                         = "${var.name_prefix}-publish-hourly"
  group_name                   = aws_scheduler_schedule_group.main.name
  schedule_expression          = "rate(1 hour)"
  schedule_expression_timezone = "UTC"
  end_date                     = "2026-11-27T10:12:00Z"
  state                        = local.schedule_state

  flexible_time_window { mode = "OFF" }
  target {
    arn      = aws_lambda_function.publisher.arn
    role_arn = aws_iam_role.scheduler.arn
    retry_policy {
      maximum_event_age_in_seconds = 3600
      maximum_retry_attempts       = 1
    }
  }
}
