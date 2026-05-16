from sqlalchemy import Column, Integer, String, DateTime, Enum, Text, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from datetime import datetime

from src.database import Base


class NotificationChannel(str, enum.Enum):
    SMS = "sms"
    EMAIL = "email"


class NotificationPriority(str, enum.Enum):
    HIGH = "high"  # Transactional notifications
    NORMAL = "normal"  # Marketing notifications
    LOW = "low"  # Bulk notifications


class NotificationStatus(str, enum.Enum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    DISCARDED = "discarded"


class Notification(Base):
    __tablename__ = "notifications"
    
    id = Column(Integer, primary_key=True, index=True)
    external_id = Column(String, unique=True, index=True, nullable=False)  # For idempotency
    channel = Column(Enum(NotificationChannel), nullable=False)
    priority = Column(Enum(NotificationPriority), default=NotificationPriority.NORMAL)
    recipient_id = Column(String, nullable=False, index=True)
    recipient_address = Column(String, nullable=False)  # Phone number or email
    subject = Column(String, nullable=True)  # For email only
    message = Column(Text, nullable=False)
    status = Column(Enum(NotificationStatus), default=NotificationStatus.QUEUED)
    provider_message_id = Column(String, nullable=True)  # ID from external provider
    provider_response = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    max_retries = Column(Integer, default=3)
    scheduled_at = Column(DateTime, default=func.now())
    sent_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    failed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Indexes for common queries
    __table_args__ = (
        Index('idx_notification_recipient_status', 'recipient_id', 'status'),
        Index('idx_notification_priority_status', 'priority', 'status', 'scheduled_at'),
        Index('idx_notification_external_id', 'external_id', unique=True),
    )


class NotificationHistory(Base):
    __tablename__ = "notification_history"
    
    id = Column(Integer, primary_key=True, index=True)
    notification_id = Column(Integer, ForeignKey('notifications.id'), nullable=False)
    old_status = Column(Enum(NotificationStatus), nullable=True)
    new_status = Column(Enum(NotificationStatus), nullable=False)
    provider_response = Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.now())
    
    notification = relationship("Notification", backref="history")


class RateLimit(Base):
    __tablename__ = "rate_limits"
    
    id = Column(Integer, primary_key=True, index=True)
    recipient_id = Column(String, nullable=False, index=True)
    channel = Column(Enum(NotificationChannel), nullable=False)
    count = Column(Integer, default=0)
    window_start = Column(DateTime, default=func.now())
    window_end = Column(DateTime, nullable=False)
    
    __table_args__ = (
        Index('idx_rate_limit_recipient_channel', 'recipient_id', 'channel'),
    )