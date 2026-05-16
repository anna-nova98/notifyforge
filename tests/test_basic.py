"""Basic tests for the notification service."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.main import app
from src.database import Base, get_db
from src.config import settings

# Create test database
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    """Override the database dependency for testing."""
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

# Create test client
client = TestClient(app)


@pytest.fixture(scope="function")
def test_db():
    """Create a fresh database for each test."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def test_root_endpoint():
    """Test the root endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "service" in data
    assert "version" in data
    assert "status" in data
    assert data["status"] == "running"


def test_health_endpoint(test_db):
    """Test the health endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


def test_docs_endpoint():
    """Test the docs endpoint."""
    response = client.get("/docs")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_openapi_endpoint():
    """Test the OpenAPI endpoint."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    data = response.json()
    assert "openapi" in data
    assert "info" in data
    assert "paths" in data


def test_bulk_notification_endpoint_validation():
    """Test bulk notification endpoint validation."""
    # Test missing required fields
    response = client.post("/api/v1/notifications/bulk", json={})
    assert response.status_code == 422
    
    # Test invalid channel
    response = client.post("/api/v1/notifications/bulk", json={
        "channel": "invalid",
        "message": "Test message",
        "recipient_ids": ["user1"]
    })
    assert response.status_code == 422
    
    # Test empty recipient list
    response = client.post("/api/v1/notifications/bulk", json={
        "channel": "sms",
        "message": "Test message",
        "recipient_ids": []
    })
    assert response.status_code == 422
    
    # Test SMS message too long
    long_message = "x" * 161
    response = client.post("/api/v1/notifications/bulk", json={
        "channel": "sms",
        "message": long_message,
        "recipient_ids": ["user1"]
    })
    assert response.status_code == 422


def test_notification_history_endpoint_validation():
    """Test notification history endpoint validation."""
    # Test with invalid status
    response = client.get("/api/v1/notifications/user1?status=invalid")
    assert response.status_code == 422
    
    # Test with valid status
    response = client.get("/api/v1/notifications/user1?status=queued")
    assert response.status_code == 200
    
    # Test with pagination parameters
    response = client.get("/api/v1/notifications/user1?limit=10&offset=0")
    assert response.status_code == 200


def test_service_configuration():
    """Test service configuration."""
    from src.config import settings
    assert hasattr(settings, "app_name")
    assert hasattr(settings, "database_url")
    assert hasattr(settings, "redis_url")
    assert hasattr(settings, "kafka_bootstrap_servers")
    assert hasattr(settings, "debug")
    assert hasattr(settings, "log_level")


def test_models_enum_values():
    """Test model enum values."""
    from src.models import NotificationChannel, NotificationPriority, NotificationStatus
    
    # Test NotificationChannel enum
    assert NotificationChannel.SMS.value == "sms"
    assert NotificationChannel.EMAIL.value == "email"
    
    # Test NotificationPriority enum
    assert NotificationPriority.HIGH.value == "high"
    assert NotificationPriority.NORMAL.value == "normal"
    assert NotificationPriority.LOW.value == "low"
    
    # Test NotificationStatus enum
    assert NotificationStatus.QUEUED.value == "queued"
    assert NotificationStatus.SENT.value == "sent"
    assert NotificationStatus.DELIVERED.value == "delivered"
    assert NotificationStatus.FAILED.value == "failed"
    assert NotificationStatus.DISCARDED.value == "discarded"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])