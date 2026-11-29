variable "api_name" {
  description = "Nombre del HTTP API"
  type        = string
}

variable "stage_name" {
  description = "Nombre del stage"
  type        = string
  default     = "$default"
}

variable "backend_lambda_name" {
  description = "Nombre de EmotionLabBackendFunction"
  type        = string
}

variable "test_lambda_name" {
  description = "Nombre de EmotionLabTestFunction"
  type        = string
}

variable "backend_lambda_arn" {
  type = string
}

variable "test_lambda_arn" {
  type = string
}

variable "cors_allowed_origins" {
  type = list(string)
}

resource "aws_apigatewayv2_api" "this" {
  name          = var.api_name
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins     = var.cors_allowed_origins
    allow_methods     = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    allow_headers     = ["Content-Type", "Authorization"]
    allow_credentials = false
    max_age           = 3600
  }
}

# ============================================================
# BACKEND
# ============================================================

resource "aws_apigatewayv2_integration" "backend" {
  api_id = aws_apigatewayv2_api.this.id

  integration_type       = "AWS_PROXY"
  integration_uri        = var.backend_lambda_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
  timeout_milliseconds   = 30000

  depends_on = [
    aws_lambda_permission.backend
  ]
}

resource "aws_apigatewayv2_route" "backend" {
  api_id    = aws_apigatewayv2_api.this.id
  route_key = "ANY /{proxy+}"
  target    = "integrations/${aws_apigatewayv2_integration.backend.id}"
}

# ============================================================
# RUTA DE IDENTIFICACIÓN DE SESIÓN DEL LENTE
# ============================================================
# El especialista envía el displayCode de 6 dígitos; el backend lo
# valida contra el API Gateway HTTPS externo del lente. La ruta se declara
# de forma explícita para poder aplicarle throttling.

resource "aws_apigatewayv2_route" "session_code_resolve" {
  api_id    = aws_apigatewayv2_api.this.id
  route_key = "POST /sessions/resolve-display-code"
  target    = "integrations/${aws_apigatewayv2_integration.backend.id}"
}

locals {
  auth_route_limits = {
    "POST /auth/login"                = { rate = 5, burst = 10 }
    "POST /auth/forgot-password"      = { rate = 1, burst = 2 }
    "POST /auth/reset-password"       = { rate = 2, burst = 5 }
    "POST /auth/confirm-new-password" = { rate = 2, burst = 5 }
    "POST /auth/change-password"      = { rate = 2, burst = 5 }
  }
}

resource "aws_apigatewayv2_route" "auth_throttled" {
  for_each  = local.auth_route_limits
  api_id    = aws_apigatewayv2_api.this.id
  route_key = each.key
  target    = "integrations/${aws_apigatewayv2_integration.backend.id}"
}

resource "aws_lambda_permission" "backend" {
  statement_id  = "AllowExecutionFromApiGatewayBackend"
  action        = "lambda:InvokeFunction"
  function_name = var.backend_lambda_name
  principal     = "apigateway.amazonaws.com"

  source_arn = "${aws_apigatewayv2_api.this.execution_arn}/*/*"
}

# ============================================================
# TEST
# ============================================================

resource "aws_apigatewayv2_integration" "test" {
  api_id = aws_apigatewayv2_api.this.id

  integration_type       = "AWS_PROXY"
  integration_uri        = var.test_lambda_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
  timeout_milliseconds   = 30000

  depends_on = [
    aws_lambda_permission.test
  ]
}

resource "aws_apigatewayv2_route" "test" {
  api_id    = aws_apigatewayv2_api.this.id
  route_key = "GET /test"
  target    = "integrations/${aws_apigatewayv2_integration.test.id}"
}

resource "aws_lambda_permission" "test" {
  statement_id  = "AllowExecutionFromApiGatewayTest"
  action        = "lambda:InvokeFunction"
  function_name = var.test_lambda_name
  principal     = "apigateway.amazonaws.com"

  source_arn = "${aws_apigatewayv2_api.this.execution_arn}/*/*"
}

# ============================================================
# STAGE
# ============================================================

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.this.id
  name        = var.stage_name
  auto_deploy = true

  # Validación del displayCode: capa global de protección.
  # El limitador por IP de origen vive en el backend (HTTP 429).
  route_settings {
    route_key              = "POST /sessions/resolve-display-code"
    throttling_burst_limit = 5
    throttling_rate_limit  = 2
  }

  dynamic "route_settings" {
    for_each = local.auth_route_limits
    content {
      route_key              = route_settings.key
      throttling_burst_limit = route_settings.value.burst
      throttling_rate_limit  = route_settings.value.rate
    }
  }
}

# ============================================================
# OUTPUTS
# ============================================================

output "api_id" {
  value = aws_apigatewayv2_api.this.id
}

output "api_endpoint" {
  value = aws_apigatewayv2_api.this.api_endpoint
}
