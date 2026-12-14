terraform {
  required_version = ">= 1.6"
  required_providers {
    aws     = { source = "hashicorp/aws", version = "~> 5.0" }
    archive = { source = "hashicorp/archive", version = "~> 2.4" }
  }
  backend "s3" {} # configured via -backend-config in the workflow
}

provider "aws" {
  region = var.region
}

data "archive_file" "chat" {
  type        = "zip"
  source_dir  = "${path.module}/../app/chat"
  output_path = "${path.module}/chat.zip"
}

data "archive_file" "healer" {
  type        = "zip"
  source_dir  = "${path.module}/../app/healer"
  output_path = "${path.module}/healer.zip"
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# ---- chat Lambda ----
resource "aws_iam_role" "chat" {
  name               = "${var.name}-chat"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

resource "aws_iam_role_policy_attachment" "chat_logs" {
  role       = aws_iam_role.chat.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_lambda_function" "chat" {
  function_name    = "${var.name}-chat"
  role             = aws_iam_role.chat.arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  filename         = data.archive_file.chat.output_path
  source_code_hash = data.archive_file.chat.output_base64sha256
  timeout          = 30
  memory_size      = 128
  environment {
    variables = {
      APP_TOKEN         = var.app_token
      ANTHROPIC_API_KEY = var.anthropic_api_key
    }
  }
}

resource "aws_lambda_function_url" "chat" {
  function_name      = aws_lambda_function.chat.function_name
  authorization_type = "NONE" # app-level token check in handler
}

# ---- alarm -> SNS -> healer ----
resource "aws_sns_topic" "alerts" {
  name = "${var.name}-alerts"
}

resource "aws_cloudwatch_metric_alarm" "chat_errors" {
  alarm_name          = "${var.name}-chat-errors"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.chat.function_name }
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 3
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

resource "aws_iam_role" "healer" {
  name               = "${var.name}-healer"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

resource "aws_iam_role_policy_attachment" "healer_logs" {
  role       = aws_iam_role.healer.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "healer" {
  role = aws_iam_role.healer.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["lambda:GetFunctionConfiguration", "lambda:UpdateFunctionConfiguration"]
      Resource = aws_lambda_function.chat.arn
    }]
  })
}

resource "aws_lambda_function" "healer" {
  function_name    = "${var.name}-healer"
  role             = aws_iam_role.healer.arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  filename         = data.archive_file.healer.output_path
  source_code_hash = data.archive_file.healer.output_base64sha256
  timeout          = 30
  environment {
    variables = { TARGET_FUNCTION = aws_lambda_function.chat.function_name }
  }
}

resource "aws_sns_topic_subscription" "healer" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.healer.arn
}

resource "aws_lambda_permission" "sns" {
  statement_id  = "AllowSNS"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.healer.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.alerts.arn
}
