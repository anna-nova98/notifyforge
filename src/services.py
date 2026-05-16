from sqlalchemy.orm import Session
from sqlalchemy import func, desc, and_, or_
from typing import List, Optional, Dict, Any
import uuid
import logging
from datetime import datetime, timedelta

from src import models, schemas
from src.config import settings
from src.providers import get_provider
from src.utils import idempotency_check, rate_limit_check

logger = logging.getLogger(__name__)


def create_bulk_notifications(
    db: Session,
    external_id: str,
    channel: models.NotificationChannel,
    message: str,
    recipient_ids: List[str],
    priority: models.NotificationPriority = models.NotificationPriority.NORMAL,
    subject: Optional[str] = None
) -> List[models.Notification]:
    """
    Create bulk notifications in the database.
    
    Args:
        db: Database session
        external_id: External ID for idempotency
        channel: Notification channel (SMS/Email)
        message: Notification message
        recipient_ids: List of recipient IDs
        priority: Notification priority
        subject: Email subject (for email notifications)
    
    Returns:
        List of created notification objects
    """
    # Check idempotency
    existing = db.query(models.Notification).filter(
        models.Notification.external_id == external_id
    ).first()
    
    if existing:
        logger.info(f"Idempotency check: request with external_id {external_id} already processed")
        return [existing]
    
    notifications = []
    for recipient_id in recipient_ids:
        # Generate recipient address (in real system, this would come from user profile)
        # For now, we'll use a mock address
        if channel == models.NotificationChannel.SMS:
            recipient_address = f"+1234567890{recipient_id[-4:]}"  # Mock phone number
        else:
            recipient_address = f"user{recipient_id}@example.com"  # Mock email
        
        # Check rate limits
        if not rate_limit_check(db, recipient_id, channel):
            logger.warning(f"Rate limit exceeded for recipient {recipient_id} on channel {channel}")
            continue
        
        notification = models.Notification(
            external_id=external_id,
            channel=channel,
            priority=priority,
            recipient_id=recipient_id,
            recipient_address=recipient_address,
            subject=subject,
            message=message,
            status=models.NotificationStatus.QUEUED,
            max_retries=settings.max_retry_attempts
        )
        
        db.add(notification)
        notifications.append(notification)
    
    db.commit()
    
    # Create history entries
    for notification in notifications:
        history = models.NotificationHistory(
            notification_id=notification.id,
            new_status=models.NotificationStatus.QUEUED
        )
        db.add(history)
    
    db.commit()
    
    logger.info(f"Created {len(notifications)} notifications with external_id {external_id}")
    return notifications


def process_bulk_notifications(
    db: Session,
    external_id: str,
    channel: models.NotificationChannel,
    priority: models.NotificationPriority
):
    """
    Process bulk notifications asynchronously.
    
    This function is designed to be called as a background task.
    It processes notifications based on priority and channel.
    """
    try:
        # Get queued notifications for this bulk request
        notifications = db.query(models.Notification).filter(
            models.Notification.external_id == external_id,
            models.Notification.status == models.NotificationStatus.QUEUED
        ).all()
        
        if not notifications:
            logger.info(f"No queued notifications found for external_id {external_id}")
            return
        
        logger.info(f"Processing {len(notifications)} notifications with external_id {external_id}")
        
        # Process notifications based on priority
        # High priority notifications are processed first
        for notification in sorted(notifications, key=lambda x: x.priority.value, reverse=True):
            process_single_notification(db, notification.id)
            
    except Exception as e:
        logger.error(f"Failed to process bulk notifications {external_id}: {e}")


def process_single_notification(db: Session, notification_id: int):
    """
    Process a single notification.
    
    Args:
        db: Database session
        notification_id: ID of the notification to process
    """
    try:
        notification = db.query(models.Notification).filter(
            models.Notification.id == notification_id
        ).first()
        
        if not notification:
            logger.error(f"Notification {notification_id} not found")
            return
        
        if notification.status != models.NotificationStatus.QUEUED:
            logger.warning(f"Notification {notification_id} is not in queued state")
            return
        
        # Get provider for the channel
        provider = get_provider(notification.channel)
        
        # Send notification
        old_status = notification.status
        try:
            result = provider.send(
                recipient=notification.recipient_address,
                message=notification.message,
                subject=notification.subject
            )
            
            notification.status = models.NotificationStatus.SENT
            notification.provider_message_id = result.message_id
            notification.provider_response = result.response
            notification.sent_at = datetime.now()
            
            logger.info(f"Notification {notification_id} sent successfully via {notification.channel}")
            
        except Exception as e:
            logger.error(f"Failed to send notification {notification_id}: {e}")
            
            notification.status = models.NotificationStatus.FAILED
            notification.provider_response = str(e)
            notification.failed_at = datetime.now()
            
            # Check if we should retry
            if notification.retry_count < notification.max_retries:
                notification.status = models.NotificationStatus.QUEUED
                notification.retry_count += 1
                logger.info(f"Notification {notification_id} queued for retry ({notification.retry_count}/{notification.max_retries})")
        
        # Update notification
        db.add(notification)
        
        # Create history entry
        history = models.NotificationHistory(
            notification_id=notification.id,
            old_status=old_status,
            new_status=notification.status,
            provider_response=notification.provider_response
        )
        db.add(history)
        
        db.commit()
        
    except Exception as e:
        logger.error(f"Failed to process notification {notification_id}: {e}")
        db.rollback()


def get_notifications_by_recipient(
    db: Session,
    recipient_id: str,
    status: Optional[models.NotificationStatus] = None,
    limit: int = 100,
    offset: int = 0
) -> List[models.Notification]:
    """
    Get notifications for a specific recipient.
    
    Args:
        db: Database session
        recipient_id: Recipient ID
        status: Optional status filter
        limit: Maximum number of results
        offset: Result offset for pagination
    
    Returns:
        List of notification objects
    """
    query = db.query(models.Notification).filter(
        models.Notification.recipient_id == recipient_id
    )
    
    if status:
        query = query.filter(models.Notification.status == status)
    
    return query.order_by(desc(models.Notification.created_at)).offset(offset).limit(limit).all()


def get_notification_by_id(db: Session, notification_id: int) -> Optional[models.Notification]:
    """
    Get a notification by ID.
    
    Args:
        db: Database session
        notification_id: Notification ID
    
    Returns:
        Notification object or None
    """
    return db.query(models.Notification).filter(
        models.Notification.id == notification_id
    ).first()


def update_notification_status(
    db: Session,
    notification_id: int,
    status: models.NotificationStatus,
    provider_message_id: Optional[str] = None,
    provider_response: Optional[str] = None
) -> Optional[models.Notification]:
    """
    Update notification status.
    
    Args:
        db: Database session
        notification_id: Notification ID
        status: New status
        provider_message_id: Optional provider message ID
        provider_response: Optional provider response
    
    Returns:
        Updated notification object or None
    """
    notification = get_notification_by_id(db, notification_id)
    if not notification:
        return None
    
    old_status = notification.status
    notification.status = status
    
    if provider_message_id:
        notification.provider_message_id = provider_message_id
    
    if provider_response:
        notification.provider_response = provider_response
    
    # Update timestamps based on status
    now = datetime.now()
    if status == models.NotificationStatus.DELIVERED:
        notification.delivered_at = now
    elif status == models.NotificationStatus.FAILED:
        notification.failed_at = now
    
    # Create history entry
    history = models.NotificationHistory(
        notification_id=notification.id,
        old_status=old_status,
        new_status=status,
        provider_response=provider_response
    )
    db.add(history)
    
    db.commit()
    db.refresh(notification)
    
    return notification


def get_service_statistics(db: Session) -> Dict[str, Any]:
    """
    Get service statistics.
    
    Args:
        db: Database session
    
    Returns:
        Dictionary with service statistics
    """
    # Total notifications
    total = db.query(func.count(models.Notification.id)).scalar() or 0
    
    # Notifications by status
    status_counts = db.query(
        models.Notification.status,
        func.count(models.Notification.id)
    ).group_by(models.Notification.status).all()
    
    status_dict = {status.value: count for status, count in status_counts}
    
    # Notifications by channel
    channel_counts = db.query(
        models.Notification.channel,
        func.count(models.Notification.id)
    ).group_by(models.Notification.channel).all()
    
    channel_dict = {channel.value: count for channel, count in channel_counts}
    
    # Notifications by priority
    priority_counts = db.query(
        models.Notification.priority,
        func.count(models.Notification.id)
    ).group_by(models.Notification.priority).all()
    
    priority_dict = {priority.value: count for priority, count in priority_counts}
    
    # Average processing time for delivered notifications
    avg_time = db.query(
        func.avg(
            func.extract('epoch', models.Notification.delivered_at - models.Notification.sent_at)
        )
    ).filter(
        models.Notification.status == models.NotificationStatus.DELIVERED,
        models.Notification.delivered_at.isnot(None),
        models.Notification.sent_at.isnot(None)
    ).scalar()
    
    return {
        "total_notifications": total,
        "queued_notifications": status_dict.get("queued", 0),
        "sent_notifications": status_dict.get("sent", 0),
        "delivered_notifications": status_dict.get("delivered", 0),
        "failed_notifications": status_dict.get("failed", 0),
        "discarded_notifications": status_dict.get("discarded", 0),
        "by_channel": channel_dict,
        "by_priority": priority_dict,
        "average_processing_time": float(avg_time) if avg_time else None
    }


def cleanup_old_notifications(db: Session, days: int = 30):
    """
    Clean up old notifications.
    
    Args:
        db: Database session
        days: Number of days to keep notifications
    """
    cutoff_date = datetime.now() - timedelta(days=days)
    
    # Delete old notification history
    db.query(models.NotificationHistory).filter(
        models.NotificationHistory.created_at < cutoff_date
    ).delete()
    
    # Delete old rate limits
    db.query(models.RateLimit).filter(
        models.RateLimit.window_end < cutoff_date
    ).delete()
    
    db.commit()
    
    logger.info(f"Cleaned up notifications older than {days} days")