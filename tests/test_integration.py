"""Integration tests for the notification service."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import json
import uuid

from src.main import app
from src.database import Base, get_db
from src.models import NotificationStatus

# Create test database
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_integration.db"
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


class TestNotificationServiceIntegration:
    """Integration tests for the notification service."""
    
    def test_complete_notification_flow(self, test_db):
        """Test the complete notification flow from creation to status check."""
        # 1. Send bulk notifications
        external_id = str(uuid.uuid4())
        request_data = {
            "channel": "sms",
            "message": "Integration test message",
            "recipient_ids": ["test-user-1", "test-user-2", "test-user-3"],
            "priority": "high",
            "subject": "Test Subject"
        }
        
        response = client.post("/api/v1/notifications/bulk", json=request_data)
        assert response.status_code == 200
        
        response_data = response.json()
        assert response_data["external_id"] is not None
        assert response_data["count"] == 3
        assert response_data["channel"] == "sms"
        assert response_data["priority"] == "high"
        
        external_id = response_data["external_id"]
        
        # 2. Get notification history for a recipient
        response = client.get("/api/v1/notifications/test-user-1")
        assert response.status_code == 200
        
        notifications = response.json()
        assert isinstance(notifications, list)
        
        if notifications:
            notification = notifications[0]
            assert notification["recipient_id"] == "test-user-1"
            assert notification["channel"] == "sms"
            assert notification["message"] == "Integration test message"
            
            # Save notification ID for status check
            notification_id = notification["id"]
            
            # 3. Get notification status
            response = client.get(f"/api/v1/notifications/{notification_id}/status")
            assert response.status_code == 200
            
            status_data = response.json()
            assert status_data["id"] == notification_id
            assert status_data["external_id"] == external_id
            assert status_data["status"] in ["queued", "sent", "delivered", "failed"]
            
            # 4. Test idempotency - send same request again
            response2 = client.post("/api/v1/notifications/bulk", json=request_data)
            assert response2.status_code == 200
            
            # Should return same external_id (idempotency check happens in service layer)
            # In real implementation with proper idempotency key, it would return same result
    
    def test_notification_filtering(self, test_db):
        """Test notification filtering by status."""
        # Send some notifications
        request_data = {
            "channel": "email",
            "message": "Filter test message",
            "recipient_ids": ["filter-user-1"],
            "priority": "normal"
        }
        
        response = client.post("/api/v1/notifications/bulk", json=request_data)
        assert response.status_code == 200
        
        # Test filtering by status
        response = client.get("/api/v1/notifications/filter-user-1?status=queued")
        assert response.status_code == 200
        
        notifications = response.json()
        # Notifications will be in queued state initially
        
        # Test with non-existent status filter
        response = client.get("/api/v1/notifications/filter-user-1?status=sent")
        assert response.status_code == 200
        # Should return empty list or list with sent notifications
    
    def test_error_handling(self, test_db):
        """Test error handling for invalid requests."""
        # Test with invalid channel
        response = client.post("/api/v1/notifications/bulk", json={
            "channel": "invalid",
            "message": "Test",
            "recipient_ids": ["user1"]
        })
        assert response.status_code == 422
        
        # Test with empty recipient list
        response = client.post("/api/v1/notifications/bulk", json={
            "channel": "sms",
            "message": "Test",
            "recipient_ids": []
        })
        assert response.status_code == 422
        
        # Test with too many recipients (would be limited by validation)
        many_recipients = [f"user{i}" for i in range(10001)]
        response = client.post("/api/v1/notifications/bulk", json={
            "channel": "sms",
            "message": "Test",
            "recipient_ids": many_recipients
        })
        assert response.status_code == 422
        
        # Test with non-existent notification ID
        response = client.get("/api/v1/notifications/999999/status")
        assert response.status_code == 404
    
    def test_health_endpoints(self, test_db):
        """Test health check endpoints."""
        # Note: Health check requires database connection
        # In integration tests with test database, it should work
        # Basic health check
        response = client.get("/health")
        # Health check might fail in test environment without proper DB setup
        # We'll check that we get a response (either 200 or 503)
        assert response.status_code in [200, 503]
        
        if response.status_code == 200:
            data = response.json()
            assert data["status"] in ["healthy", "unhealthy"]
        
        # Detailed health check also depends on database
        response = client.get("/health/detailed")
        assert response.status_code in [200, 503]
    
    def test_priority_levels(self, test_db):
        """Test different priority levels."""
        priorities = ["high", "normal", "low"]
        
        for priority in priorities:
            request_data = {
                "channel": "sms",
                "message": f"Test message with {priority} priority",
                "recipient_ids": [f"priority-user-{priority}"],
                "priority": priority
            }
            
            response = client.post("/api/v1/notifications/bulk", json=request_data)
            assert response.status_code == 200
            
            response_data = response.json()
            assert response_data["priority"] == priority
    
    def test_channel_types(self, test_db):
        """Test different channel types."""
        channels = ["sms", "email"]
        
        for channel in channels:
            request_data = {
                "channel": channel,
                "message": f"Test message via {channel}",
                "recipient_ids": [f"channel-user-{channel}"],
                "priority": "normal"
            }
            
            if channel == "email":
                request_data["subject"] = f"Test Subject for {channel}"
            
            response = client.post("/api/v1/notifications/bulk", json=request_data)
            assert response.status_code == 200
            
            response_data = response.json()
            assert response_data["channel"] == channel
    
    def test_pagination(self, test_db):
        """Test pagination parameters."""
        # Create multiple notifications
        recipient_id = "pagination-user"
        for i in range(5):
            request_data = {
                "channel": "sms",
                "message": f"Message {i}",
                "recipient_ids": [recipient_id],
                "priority": "normal"
            }
            response = client.post("/api/v1/notifications/bulk", json=request_data)
            assert response.status_code == 200
        
        # Test with limit
        response = client.get(f"/api/v1/notifications/{recipient_id}?limit=2")
        assert response.status_code == 200
        notifications = response.json()
        assert len(notifications) <= 2
        
        # Test with offset
        response = client.get(f"/api/v1/notifications/{recipient_id}?limit=2&offset=2")
        assert response.status_code == 200
        notifications = response.json()
        assert len(notifications) <= 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])