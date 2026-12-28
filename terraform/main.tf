# Reference infrastructure. NOT applied or validated in this repo (no AWS account used).
# Review, run `terraform init && terraform validate && terraform plan` before use.
terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = ">= 5.0" }
  }
}

variable "function_timeout" { default = 30 }
variable "max_receive_count" { default = 5 }
variable "lambda_zip" { description = "Path to a zip of handler.py plus an entry module" }
variable "lambda_role_arn" { description = "Execution role with SQS, DynamoDB and logs permissions" }

resource "aws_sqs_queue" "dlq" {
  name                      = "orders-dlq"
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "main" {
  name = "orders"
  # AWS guidance: visibility timeout at least 6x the function timeout.
  visibility_timeout_seconds = var.function_timeout * 6
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dlq.arn
    maxReceiveCount     = var.max_receive_count
  })
}

resource "aws_dynamodb_table" "idempotency" {
  name         = "idempotency-keys"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  attribute {
    name = "pk"
    type = "S"
  }
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}

resource "aws_lambda_function" "consumer" {
  function_name = "orders-consumer"
  runtime       = "python3.12"
  handler       = "entry.handler"
  filename      = var.lambda_zip
  role          = var.lambda_role_arn
  timeout       = var.function_timeout
  environment {
    variables = { TABLE = aws_dynamodb_table.idempotency.name }
  }
}

resource "aws_lambda_event_source_mapping" "sqs" {
  event_source_arn        = aws_sqs_queue.main.arn
  function_name           = aws_lambda_function.consumer.arn
  batch_size              = 10
  function_response_types = ["ReportBatchItemFailures"]
}
