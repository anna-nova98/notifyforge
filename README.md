# Notification Service

A microservice for sending and managing notifications with priority queuing and delivery guarantees.

## Features

- **Mass Notification Sending**: Send SMS or Email notifications to multiple recipients
- **Priority Traffic**: High-priority notifications (transactional) are processed before normal/low priority (marketing)
- **Delivery Status Tracking**: Detailed status tracking (queued, sent, delivered, failed, discarded)
- **Idempotency**: Protection against duplicate message sending
- **Retry Mechanisms**: Automatic retry for failed deliveries
- **Rate Limiting**: Per-recipient rate limiting to prevent abuse
- **Cloud Native**: Docker containerized with docker-compose for easy deployment

## Technology Stack

- **Language**: Python 3.11
- **Framework**: FastAPI
- **Database**: PostgreSQL
- **Message Broker**: Apache Kafka
- **Cache**: Redis
- **Task Queue**: Celery
- **Containerization**: Docker & Docker Compose

## Architecture

The service follows a microservices architecture with:

1. **API Layer**: FastAPI REST API for receiving notification requests
2. **Processing Layer**: Celery workers for async notification processing
3. **Storage Layer**: PostgreSQL for persistent storage, Redis for caching
4. **Message Queue**: Kafka for reliable message delivery
5. **Provider Layer**: Mock providers for SMS/Email (easily replaceable with real providers)

## Getting Started

### Prerequisites

- Docker and Docker Compose
- Git

### Installation

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd notifyforge
   ```

2. Start the services:
   ```bash
   docker-compose up -d
   ```

3. Wait for all services to start (check with `docker-compose ps`)

4. Access the API documentation at: http://localhost:8000/docs

### Environment Variables

Create a `.env` file in the project root to override default settings:

```env
# Database
DATABASE_URL=postgresql://notification_user:notification_pass@postgres:5432/notification_db

# Redis
REDIS_URL=redis://redis:6379/0

# Kafka
KAFKA_BOOTSTRAP_SERVERS=kafka:9092
KAFKA_NOTIFICATION_TOPIC=notifications
KAFKA_PRIORITY_TOPIC=priority_notifications

# Application
APP_NAME=Notification Service
DEBUG=false
LOG_LEVEL=INFO

# External Providers (mock)
SMS_PROVIDER_URL=http://mock-sms-provider:8080
EMAIL_PROVIDER_URL=http://mock-email-provider:8080

# Retry settings
MAX_RETRY_ATTEMPTS=3
RETRY_DELAY_SECONDS=5
```

## API Documentation

### Send Bulk Notifications

```http
POST /api/v1/notifications/bulk
Content-Type: application/json

{
  "channel": "sms",
  "message": "Your verification code is 123456",
  "recipient_ids": ["user1", "user2", "user3"],
  "priority": "high",
  "subject": "Verification Code"  # Optional, for email only
}
```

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

### Get Notification History

```http
GET /api/v1/notifications/{recipient_id}
```

**Query Parameters:**
- `status`: Filter by status (queued, sent, delivered, failed, discarded)
- `limit`: Number of results (default: 100)
- `offset`: Pagination offset (default: 0)

### Get Notification Status

```http
GET /api/v1/notifications/{notification_id}/status
```

### Retry Failed Notification

```http
POST /api/v1/notifications/{notification_id}/retry
```

### Health Checks

```http
GET /health
GET /health/detailed
```

## Priority System

The service supports three priority levels:

1. **High**: Transactional notifications (verification codes, security alerts)
   - Processed immediately
   - Highest retry priority
   - Bypasses rate limits for critical messages

2. **Normal**: Important notifications (order confirmations, updates)
   - Processed within seconds
   - Standard retry logic

3. **Low**: Marketing/bulk notifications
   - Processed during off-peak hours
   - Limited retry attempts
   - Strict rate limiting

## Idempotency

The service ensures idempotency through:

1. **Client-provided external_id**: Clients should generate a unique ID for each request
2. **Content-based deduplication**: Messages with same content to same recipient within 24 hours are deduplicated
3. **Redis caching**: Fast duplicate detection using Redis

## Rate Limiting

Rate limits are applied per recipient per channel:
- Default: 100 messages per hour per recipient
- Configurable via environment variables
- High-priority messages can bypass rate limits

## Testing

### Running Tests

```bash
# Run unit tests
docker-compose exec notification-service pytest tests/unit -v

# Run integration tests
docker-compose exec notification-service pytest tests/integration -v

# Run all tests with coverage
docker-compose exec notification-service pytest tests/ -v --cov=src --cov-report=html
```

### Test Structure

- `tests/unit/`: Unit tests for individual components
- `tests/integration/`: Integration tests for API endpoints
- `tests/fixtures/`: Test fixtures and factories

## Monitoring

### Logs

View service logs:
```bash
docker-compose logs -f notification-service
docker-compose logs -f celery-worker
```

### Metrics

The service exposes Prometheus metrics at `/metrics` (to be implemented).

### Health Checks

Use the health endpoints to monitor service status:
- `/health`: Basic health check
- `/health/detailed`: Detailed health with statistics

## Deployment

### Production Considerations

1. **Secrets Management**: Use Docker secrets or a secrets manager (Hashicorp Vault, AWS Secrets Manager)
2. **Monitoring**: Integrate with Prometheus and Grafana
3. **Logging**: Use structured logging with JSON format
4. **Scaling**: Scale Celery workers based on queue length
5. **High Availability**: Deploy multiple instances behind a load balancer

### Kubernetes Deployment

See `kubernetes/` directory for sample Kubernetes manifests.

## Development

### Local Development

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   pip install -r requirements-dev.txt
   ```

2. Start dependencies:
   ```bash
   docker-compose up -d postgres redis kafka zookeeper
   ```

3. Run the application:
   ```bash
   uvicorn src.main:app --reload
   ```

4. Run Celery worker:
   ```bash
   celery -A src.worker.celery_app worker --loglevel=info
   ```

5. Run Celery beat:
   ```bash
   celery -A src.worker.celery_app beat --loglevel=info
   ```

### Code Quality

```bash
# Format code
black src tests

# Lint code
flake8 src tests

# Type checking
mypy src

# Security scanning
bandit -r src
```

## Project Structure

```
notifyforge/
├── src/                    # Application source code
│   ├── api.py             # API routes
│   ├── config.py          # Configuration
│   ├── database.py        # Database connection
│   ├── main.py            # FastAPI application
│   ├── models.py          # SQLAlchemy models
│   ├── schemas.py         # Pydantic schemas
│   ├── services.py        # Business logic
│   ├── providers.py       # Notification providers
│   ├── utils.py           # Utility functions
│   └── worker.py          # Celery tasks
├── tests/                 # Test suite
├── docker/               # Docker configuration
├── alembic/              # Database migrations
├── docker-compose.yml    # Service orchestration
├── requirements.txt      # Python dependencies
└── README.md            # This file
```

## License

MIT License

## Support

For issues and feature requests, please use the GitHub issue tracker.