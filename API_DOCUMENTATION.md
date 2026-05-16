# API Documentation

## Base URL
```
http://localhost:8000/api/v1
```

## Authentication
Currently, the API does not require authentication for simplicity. In production, you should add API key authentication or JWT tokens.

## Endpoints

### 1. Send Bulk Notifications

Send notifications to multiple recipients via SMS or Email.

**Endpoint:** `POST /notifications/bulk`

**Request Body:**
```json
{
  "channel": "sms",
  "message": "Your verification code is 123456",
  "recipient_ids": ["user1", "user2", "user3"],
  "priority": "high",
  "subject": "Verification Code"
}
```

**Parameters:**
- `channel` (required): `sms` or `email`
- `message` (required): Notification message (max 1600 chars, SMS max 160 chars)
- `recipient_ids` (required): Array of recipient IDs (max 10000 per request)
- `priority` (optional): `high`, `normal` (default), or `low`
- `subject` (optional): Email subject (for email notifications only)

**Response:**
```json
{
  "external_id": "550e8400-e29b-41d4-a716-446655440000",
  "message": "Notifications queued for processing",
  "count": 3,
  "channel": "sms",
  "priority": "high"
}
```

**Status Codes:**
- `201 Created`: Notifications queued successfully
- `400 Bad Request`: Invalid request parameters
- `422 Unprocessable Entity`: Validation error
- `500 Internal Server Error`: Server error

### 2. Get Notification History

Get notification history for a specific recipient.

**Endpoint:** `GET /notifications/{recipient_id}`

**Query Parameters:**
- `status` (optional): Filter by status (`queued`, `sent`, `delivered`, `failed`, `discarded`)
- `limit` (optional): Number of results (default: 100, max: 1000)
- `offset` (optional): Pagination offset (default: 0)

**Response:**
```json
[
  {
    "id": 1,
    "external_id": "550e8400-e29b-41d4-a716-446655440000",
    "channel": "sms",
    "priority": "high",
    "recipient_id": "user1",
    "recipient_address": "+12345678901",
    "subject": null,
    "message": "Your verification code is 123456",
    "status": "delivered",
    "provider_message_id": "sms_abc123",
    "retry_count": 0,
    "max_retries": 3,
    "scheduled_at": "2026-05-16T19:30:00Z",
    "sent_at": "2026-05-16T19:30:05Z",
    "delivered_at": "2026-05-16T19:30:10Z",
    "failed_at": null,
    "created_at": "2026-05-16T19:30:00Z",
    "updated_at": "2026-05-16T19:30:10Z"
  }
]
```

**Status Codes:**
- `200 OK`: Success
- `404 Not Found`: Recipient not found
- `500 Internal Server Error`: Server error

### 3. Get Notification Status

Get detailed status of a specific notification.

**Endpoint:** `GET /notifications/{notification_id}/status`

**Response:**
```json
{
  "id": 1,
  "external_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "delivered",
  "provider_message_id": "sms_abc123",
  "provider_response": "Mock SMS provider: Message delivered",
  "retry_count": 0,
  "max_retries": 3,
  "scheduled_at": "2026-05-16T19:30:00Z",
  "sent_at": "2026-05-16T19:30:05Z",
  "delivered_at": "2026-05-16T19:30:10Z",
  "failed_at": null,
  "created_at": "2026-05-16T19:30:00Z",
  "updated_at": "2026-05-16T19:30:10Z"
}
```

**Status Codes:**
- `200 OK`: Success
- `404 Not Found`: Notification not found
- `500 Internal Server Error`: Server error

### 4. Retry Failed Notification

Retry a failed notification.

**Endpoint:** `POST /notifications/{notification_id}/retry`

**Response:**
```json
{
  "id": 1,
  "external_id": "550e8400-e29b-41d4-a716-446655440000",
  "channel": "sms",
  "priority": "high",
  "recipient_id": "user1",
  "recipient_address": "+12345678901",
  "subject": null,
  "message": "Your verification code is 123456",
  "status": "queued",
  "provider_message_id": null,
  "retry_count": 1,
  "max_retries": 3,
  "scheduled_at": "2026-05-16T19:30:00Z",
  "sent_at": null,
  "delivered_at": null,
  "failed_at": "2026-05-16T19:30:05Z",
  "created_at": "2026-05-16T19:30:00Z",
  "updated_at": "2026-05-16T19:35:00Z"
}
```

**Status Codes:**
- `200 OK`: Notification queued for retry
- `400 Bad Request`: Notification not in failed state
- `404 Not Found`: Notification not found
- `500 Internal Server Error`: Server error

### 5. Health Check

Check service health.

**Endpoint:** `GET /health`

**Response:**
```json
{
  "status": "healthy",
  "database": "connected",
  "service": "Notification Service"
}
```

### 6. Detailed Health Check

Get detailed health information with statistics.

**Endpoint:** `GET /health/detailed`

**Response:**
```json
{
  "status": "healthy",
  "database": "connected",
  "statistics": {
    "total_notifications": 150,
    "queued_notifications": 10,
    "sent_notifications": 120,
    "delivered_notifications": 100,
    "failed_notifications": 15,
    "discarded_notifications": 5,
    "by_channel": {
      "sms": 100,
      "email": 50
    },
    "by_priority": {
      "high": 30,
      "normal": 100,
      "low": 20
    },
    "average_processing_time": 5.2
  }
}
```

## Error Responses

All error responses follow this format:

```json
{
  "error": "Error message",
  "detail": "Detailed error description",
  "code": "ERROR_CODE",
  "timestamp": "2026-05-16T19:30:00Z"
}
```

**Common Error Codes:**
- `VALIDATION_ERROR`: Request validation failed
- `NOT_FOUND`: Resource not found
- `RATE_LIMIT_EXCEEDED`: Rate limit exceeded
- `DUPLICATE_REQUEST`: Duplicate notification request
- `PROVIDER_ERROR`: External provider error
- `INTERNAL_ERROR`: Internal server error

## Rate Limiting

The API implements rate limiting:
- Default: 100 requests per hour per IP address
- Bulk notifications: Limited to 10000 recipients per request
- Per-recipient limits: Configurable via environment variables

Rate limit headers are included in responses:
- `X-RateLimit-Limit`: Maximum requests per period
- `X-RateLimit-Remaining`: Remaining requests in current period
- `X-RateLimit-Reset`: Time when rate limit resets (Unix timestamp)

## Idempotency

To ensure idempotency:
1. Include an `X-Idempotency-Key` header with a unique value
2. The service will deduplicate requests with the same key
3. Duplicate requests return the original response

Example header:
```
X-Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
```

## Priority System

### High Priority
- Use for: Verification codes, security alerts, transaction confirmations
- Processing: Immediate
- Rate limits: Can bypass for critical messages
- Retry policy: Aggressive retry with short delays

### Normal Priority (Default)
- Use for: Order updates, account notifications
- Processing: Within seconds
- Rate limits: Standard limits apply
- Retry policy: Standard retry with exponential backoff

### Low Priority
- Use for: Marketing emails, newsletters, promotions
- Processing: During off-peak hours
- Rate limits: Strict limits apply
- Retry policy: Limited retry attempts

## Webhooks (Future Enhancement)

The service can send webhooks for delivery status updates. Configure webhook URL in environment variables.

**Webhook Payload:**
```json
{
  "message_id": "sms_abc123",
  "status": "delivered",
  "timestamp": "2026-05-16T19:30:10Z",
  "error_code": null,
  "error_message": null,
  "metadata": {
    "recipient_id": "user1",
    "channel": "sms",
    "external_id": "550e8400-e29b-41d4-a716-446655440000"
  }
}
```

## Testing with cURL

### Send Bulk SMS Notifications
```bash
curl -X POST "http://localhost:8000/api/v1/notifications/bulk" \
  -H "Content-Type: application/json" \
  -H "X-Idempotency-Key: $(uuidgen)" \
  -d '{
    "channel": "sms",
    "message": "Test message",
    "recipient_ids": ["user1", "user2"],
    "priority": "high"
  }'
```

### Get Notification History
```bash
curl "http://localhost:8000/api/v1/notifications/user1?status=delivered&limit=10"
```

### Health Check
```bash
curl "http://localhost:8000/health"
```

## Postman Collection

A Postman collection is available in the `postman/` directory for easy API testing.

## Swagger Documentation

Interactive API documentation is available at:
- Swagger UI: http://localhost:8000/docs
- OpenAPI Schema: http://localhost:8000/openapi.json