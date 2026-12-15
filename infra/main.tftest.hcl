# Runs against a fake provider: no AWS account, nothing is created.
mock_provider "aws" {
  mock_resource "aws_dynamodb_table" {
    defaults = { arn = "arn:aws:dynamodb:eu-north-1:123456789012:table/secret-note" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/secret-note" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:eu-north-1:123456789012:log-group:/aws/lambda/secret-note" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { invoke_arn = "arn:aws:apigateway:eu-north-1:lambda:path/2015-03-31/functions/secret-note/invocations" }
  }
  mock_resource "aws_apigatewayv2_api" {
    defaults = { execution_arn = "arn:aws:execute-api:eu-north-1:123456789012:abc123" }
  }
}

run "setup" {
  assert {
    condition = toset(flatten([
      for statement in jsondecode(aws_iam_role_policy.lambda.policy).Statement : statement.Action
      ])) == toset([
      "dynamodb:PutItem", "dynamodb:DeleteItem", "logs:CreateLogStream", "logs:PutLogEvents",
    ])
    error_message = "The function must only have the four permissions it uses."
  }

  assert {
    condition     = one(aws_dynamodb_table.notes.ttl).attribute_name == "expires_at"
    error_message = "Expired notes must be removed through expires_at."
  }

  assert {
    condition     = one(aws_apigatewayv2_stage.default.default_route_settings).throttling_rate_limit == 5
    error_message = "The public API must be throttled."
  }
}
