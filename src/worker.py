from celery import Celery
from celery.schedules import crontab
import logging
from contextlib import contextmanager

from src.config import settings
from src.database import SessionLocal
from src import services

logger = logging.getLogger(__name__)

# Create Celery app
celery_app = Celery(
    'notification_worker',
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=['src.worker']
)

# Configure Celery
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minutes
    task_soft_time_limit=25 * 60,  # 25 minutes
    worker_max_tasks_per_child=1000,
    worker_prefetch_multiplier=1,
    
    # Beat schedule
    beat_schedule={
        'process-priority-notifications': {
            'task': 'src.worker.process_priority_notifications',
            'schedule': 10.0,  # Every 10 seconds
        },
        'process-normal-notifications': {
            'task': 'src.worker.process_normal_notifications',
            'schedule': 30.0,  # Every 30 seconds
        },
        'process-low-priority-notifications': {
            'task': 'src.worker.process_low_priority_notifications',
            'schedule': 60.0,  # Every 60 seconds
        },
        'cleanup-old-notifications': {
            'task': 'src.worker.cleanup_old_notifications',
            'schedule': crontab(hour=2, minute=0),  # Daily at 2 AM
        },
        'retry-failed-notifications': {
            'task': 'src.worker.retry_failed_notifications',
            'schedule': 300.0,  # Every 5 minutes
        },
    }
)


@contextmanager
def get_db_session():
    """Get database session for Celery tasks."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@celery_app.task(bind=True, max_retries=3)
def process_priority_notifications(self):
    """Process high priority notifications."""
    try:
        with get_db_session() as db:
            # Get high priority queued notifications
            from src.models import Notification, NotificationStatus, NotificationPriority
            from sqlalchemy import desc
            
            notifications = db.query(Notification).filter(
                Notification.priority == NotificationPriority.HIGH,
                Notification.status == NotificationStatus.QUEUED
            ).order_by(desc(Notification.created_at)).limit(100).all()
            
            if not notifications:
                logger.debug("No high priority notifications to process")
                return
            
            logger.info(f"Processing {len(notifications)} high priority notifications")
            
            for notification in notifications:
                try:
                    services.process_single_notification(db, notification.id)
                except Exception as e:
                    logger.error(f"Failed to process notification {notification.id}: {e}")
                    # Don't fail the whole batch for one error
            
    except Exception as e:
        logger.error(f"Failed to process priority notifications: {e}")
        raise self.retry(countdown=60, exc=e)


@celery_app.task(bind=True, max_retries=3)
def process_normal_notifications(self):
    """Process normal priority notifications."""
    try:
        with get_db_session() as db:
            from src.models import Notification, NotificationStatus, NotificationPriority
            from sqlalchemy import desc
            
            notifications = db.query(Notification).filter(
                Notification.priority == NotificationPriority.NORMAL,
                Notification.status == NotificationStatus.QUEUED
            ).order_by(desc(Notification.created_at)).limit(50).all()
            
            if not notifications:
                logger.debug("No normal priority notifications to process")
                return
            
            logger.info(f"Processing {len(notifications)} normal priority notifications")
            
            for notification in notifications:
                try:
                    services.process_single_notification(db, notification.id)
                except Exception as e:
                    logger.error(f"Failed to process notification {notification.id}: {e}")
            
    except Exception as e:
        logger.error(f"Failed to process normal notifications: {e}")
        raise self.retry(countdown=120, exc=e)


@celery_app.task(bind=True, max_retries=3)
def process_low_priority_notifications(self):
    """Process low priority notifications."""
    try:
        with get_db_session() as db:
            from src.models import Notification, NotificationStatus, NotificationPriority
            from sqlalchemy import desc
            
            notifications = db.query(Notification).filter(
                Notification.priority == NotificationPriority.LOW,
                Notification.status == NotificationStatus.QUEUED
            ).order_by(desc(Notification.created_at)).limit(25).all()
            
            if not notifications:
                logger.debug("No low priority notifications to process")
                return
            
            logger.info(f"Processing {len(notifications)} low priority notifications")
            
            for notification in notifications:
                try:
                    services.process_single_notification(db, notification.id)
                except Exception as e:
                    logger.error(f"Failed to process notification {notification.id}: {e}")
            
    except Exception as e:
        logger.error(f"Failed to process low priority notifications: {e}")
        raise self.retry(countdown=300, exc=e)


@celery_app.task(bind=True, max_retries=3)
def retry_failed_notifications(self):
    """Retry failed notifications that haven't exceeded max retries."""
    try:
        with get_db_session() as db:
            from src.models import Notification, NotificationStatus
            from sqlalchemy import and_
            
            notifications = db.query(Notification).filter(
                and_(
                    Notification.status == NotificationStatus.FAILED,
                    Notification.retry_count < Notification.max_retries
                )
            ).all()
            
            if not notifications:
                logger.debug("No failed notifications to retry")
                return
            
            logger.info(f"Retrying {len(notifications)} failed notifications")
            
            for notification in notifications:
                try:
                    # Reset status to queued for retry
                    notification.status = NotificationStatus.QUEUED
                    db.add(notification)
                    
                    # Create history entry
                    from src.models import NotificationHistory
                    history = NotificationHistory(
                        notification_id=notification.id,
                        old_status=NotificationStatus.FAILED,
                        new_status=NotificationStatus.QUEUED,
                        provider_response="Queued for retry"
                    )
                    db.add(history)
                    
                except Exception as e:
                    logger.error(f"Failed to queue notification {notification.id} for retry: {e}")
            
            db.commit()
            
    except Exception as e:
        logger.error(f"Failed to retry failed notifications: {e}")
        raise self.retry(countdown=300, exc=e)


@celery_app.task(bind=True, max_retries=3)
def cleanup_old_notifications(self, days: int = 30):
    """Clean up old notifications and history."""
    try:
        with get_db_session() as db:
            services.cleanup_old_notifications(db, days)
            logger.info(f"Cleaned up notifications older than {days} days")
            
    except Exception as e:
        logger.error(f"Failed to cleanup old notifications: {e}")
        raise self.retry(countdown=3600, exc=e)  # Retry in 1 hour


@celery_app.task(bind=True, max_retries=3)
def send_single_notification(self, notification_id: int):
    """Send a single notification (direct task)."""
    try:
        with get_db_session() as db:
            services.process_single_notification(db, notification_id)
            
    except Exception as e:
        logger.error(f"Failed to send notification {notification_id}: {e}")
        raise self.retry(countdown=60, exc=e)


@celery_app.task(bind=True, max_retries=3)
def send_bulk_notifications_task(self, external_id: str):
    """Send bulk notifications (direct task)."""
    try:
        with get_db_session() as db:
            from src.models import Notification, NotificationChannel, NotificationPriority
            
            # Get channel and priority from first notification
            first_notification = db.query(Notification).filter(
                Notification.external_id == external_id
            ).first()
            
            if not first_notification:
                logger.error(f"No notifications found with external_id {external_id}")
                return
            
            # Process the bulk notifications
            services.process_bulk_notifications(
                db=db,
                external_id=external_id,
                channel=first_notification.channel,
                priority=first_notification.priority
            )
            
    except Exception as e:
        logger.error(f"Failed to send bulk notifications {external_id}: {e}")
        raise self.retry(countdown=120, exc=e)


if __name__ == '__main__':
    celery_app.start()