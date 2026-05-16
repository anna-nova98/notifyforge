from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum

from src.models import NotificationChannel, NotificationPriority, NotificationStatus


# Request schemas
class BulkNotificationRequest(BaseModel):
    """Request schema for bulk notification sending."""
    channel: NotificationChannel
    message: str = Field(..., min_length=1, max_length=1600)
    recipient_ids: List[str] = Field(..., min_items=1, max_items=10000)
    priority: NotificationPriority = NotificationPriority.NORMAL
    subject: Optional[str] = Field(None, max_length=255)
    
    @validator('recipient_ids')
    def validate_recipient_ids(cls, v):
        if len(v) > 10000:
            raise ValueError('Maximum 10000 recipients allowed per request')
        return v
    
    @validator('message')
    def validate_message_length(cls, v, values):
        if 'channel' in values and values['channel'] == NotificationChannel.SMS:
            if len(v) > 160:
                raise ValueError('SMS messages cannot exceed 160 characters')
        return v


class NotificationFilter(BaseModel):
    """Filter schema for notification queries."""
    recipient_id: Optional[str] = None
    status: Optional[NotificationStatus] = None
    channel: Optional[NotificationChannel] = None
    priority: Optional[NotificationPriority] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


# Response schemas
class NotificationResponse(BaseModel):
    """Response schema for a single notification."""
    id: int
    external_id: str
    channel: NotificationChannel
    priority: NotificationPriority
    recipient_id: str
    recipient_address: str
    subject: Optional[str]
    message: str
    status: NotificationStatus
    provider_message_id: Optional[str]
    retry_count: int
    max_retries: int
    scheduled_at: datetime
    sent_at: Optional[datetime]
    delivered_at: Optional[datetime]
    failed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class NotificationStatusResponse(BaseModel):
    """Detailed status response for a notification."""
    id: int
    external_id: str
    status: NotificationStatus
    provider_message_id: Optional[str]
    provider_response: Optional[str]
    retry_count: int
    max_retries: int
    scheduled_at: datetime
    sent_at: Optional[datetime]
    delivered_at: Optional[datetime]
    failed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class BulkNotificationResponse(BaseModel):
    """Response schema for bulk notification sending."""
    external_id: str
    message: str
    count: int
    channel: NotificationChannel
    priority: NotificationPriority


class NotificationHistoryResponse(BaseModel):
    """Response schema for notification history entry."""
    id: int
    notification_id: int
    old_status: Optional[NotificationStatus]
    new_status: NotificationStatus
    provider_response: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


class ServiceStatistics(BaseModel):
    """Service statistics response."""
    total_notifications: int
    queued_notifications: int
    sent_notifications: int
    delivered_notifications: int
    failed_notifications: int
    discarded_notifications: int
    by_channel: Dict[str, int]
    by_priority: Dict[str, int]
    average_processing_time: Optional[float]  # in seconds


class HealthCheckResponse(BaseModel):
    """Health check response."""
    status: str
    database: str
    redis: Optional[str] = None
    kafka: Optional[str] = None
    timestamp: datetime


# Webhook schemas
class DeliveryWebhook(BaseModel):
    """Webhook schema for delivery status updates from providers."""
    message_id: str
    status: str
    timestamp: datetime
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


# Error schemas
class ErrorResponse(BaseModel):
    """Error response schema."""
    error: str
    detail: Optional[str] = None
    code: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.now)


# Pagination schemas
class PaginatedResponse(BaseModel):
    """Base paginated response schema."""
    items: List[Any]
    total: int
    page: int
    size: int
    pages: int


class NotificationListResponse(PaginatedResponse):
    """Paginated notification list response."""
    items: List[NotificationResponse]