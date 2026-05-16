from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from typing import List, Optional
import uuid
import logging

from src.database import get_db
from src import schemas, services, models

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/notifications/bulk", response_model=schemas.BulkNotificationResponse)
async def send_bulk_notifications(
    request: schemas.BulkNotificationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Send bulk notifications to multiple recipients.
    
    This endpoint accepts a list of recipient IDs and sends notifications
    via the specified channel (SMS or Email). Notifications are processed
    asynchronously with priority support.
    """
    try:
        # Generate external ID for idempotency
        external_id = str(uuid.uuid4())
        
        # Create notifications in database
        notifications = services.create_bulk_notifications(
            db=db,
            external_id=external_id,
            channel=request.channel,
            message=request.message,
            recipient_ids=request.recipient_ids,
            priority=request.priority,
            subject=request.subject
        )
        
        # Schedule background processing
        background_tasks.add_task(
            services.process_bulk_notifications,
            db=db,
            external_id=external_id,
            channel=request.channel,
            priority=request.priority
        )
        
        return schemas.BulkNotificationResponse(
            external_id=external_id,
            message="Notifications queued for processing",
            count=len(notifications),
            channel=request.channel,
            priority=request.priority
        )
        
    except Exception as e:
        logger.error(f"Failed to send bulk notifications: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send notifications: {str(e)}"
        )


@router.get("/notifications/{recipient_id}", response_model=List[schemas.NotificationResponse])
async def get_notification_history(
    recipient_id: str,
    status: Optional[models.NotificationStatus] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """
    Get notification history for a specific recipient.
    
    Returns a list of notifications sent to the recipient, optionally
    filtered by status. Supports pagination.
    """
    try:
        notifications = services.get_notifications_by_recipient(
            db=db,
            recipient_id=recipient_id,
            status=status,
            limit=limit,
            offset=offset
        )
        
        return [
            schemas.NotificationResponse.from_orm(notification)
            for notification in notifications
        ]
        
    except Exception as e:
        logger.error(f"Failed to get notification history for {recipient_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get notification history: {str(e)}"
        )


@router.get("/notifications/{notification_id}/status", response_model=schemas.NotificationStatusResponse)
async def get_notification_status(
    notification_id: int,
    db: Session = Depends(get_db)
):
    """
    Get the current status of a specific notification.
    
    Returns detailed status information including delivery timestamps
    and provider responses.
    """
    try:
        notification = services.get_notification_by_id(db, notification_id)
        if not notification:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Notification {notification_id} not found"
            )
        
        return schemas.NotificationStatusResponse.from_orm(notification)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get status for notification {notification_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get notification status: {str(e)}"
        )


@router.post("/notifications/{notification_id}/retry", response_model=schemas.NotificationResponse)
async def retry_notification(
    notification_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Retry a failed notification.
    
    Reschedules a failed notification for another delivery attempt.
    Only notifications with status 'failed' can be retried.
    """
    try:
        notification = services.get_notification_by_id(db, notification_id)
        if not notification:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Notification {notification_id} not found"
            )
        
        if notification.status != models.NotificationStatus.FAILED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Notification {notification_id} is not in failed state"
            )
        
        # Reset notification for retry
        notification.status = models.NotificationStatus.QUEUED
        notification.retry_count += 1
        db.commit()
        
        # Schedule retry
        background_tasks.add_task(
            services.process_single_notification,
            db=db,
            notification_id=notification_id
        )
        
        return schemas.NotificationResponse.from_orm(notification)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to retry notification {notification_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retry notification: {str(e)}"
        )


@router.get("/health/detailed")
async def detailed_health_check(db: Session = Depends(get_db)):
    """
    Detailed health check endpoint.
    
    Returns comprehensive health information including:
    - Database connectivity
    - Service statistics
    - Queue status
    """
    try:
        # Check database
        db.execute("SELECT 1")
        
        # Get service statistics
        stats = services.get_service_statistics(db)
        
        return {
            "status": "healthy",
            "database": "connected",
            "statistics": stats
        }
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service unhealthy: {str(e)}"
        )