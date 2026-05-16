import hashlib
import json
import logging
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
import redis
from redis.exceptions import RedisError

from src import models
from src.config import settings

logger = logging.getLogger(__name__)

# Redis client (lazy initialization)
_redis_client = None


def get_redis_client():
    """Get Redis client (singleton)."""
    global _redis_client
    if _redis_client is None:
        try:
            _redis_client = redis.from_url(settings.redis_url)
            # Test connection
            _redis_client.ping()
            logger.info("Redis client initialized successfully")
        except RedisError as e:
            logger.error(f"Failed to initialize Redis client: {e}")
            _redis_client = None
    return _redis_client


def generate_idempotency_key(
    channel: str,
    recipient_id: str,
    message: str,
    timestamp: Optional[datetime] = None
) -> str:
    """
    Generate idempotency key for a notification request.
    
    Args:
        channel: Notification channel
        recipient_id: Recipient ID
        message: Notification message
        timestamp: Optional timestamp (defaults to current time)
    
    Returns:
        MD5 hash string
    """
    if timestamp is None:
        timestamp = datetime.now()
    
    key_data = {
        "channel": channel,
        "recipient_id": recipient_id,
        "message": message,
        "timestamp": timestamp.isoformat()
    }
    
    key_string = json.dumps(key_data, sort_keys=True)
    return hashlib.md5(key_string.encode()).hexdigest()


def idempotency_check(
    db: Session,
    external_id: str,
    recipient_id: str,
    channel: str,
    message: str
) -> bool:
    """
    Check if a notification request is a duplicate.
    
    Args:
        db: Database session
        external_id: External ID for idempotency
        recipient_id: Recipient ID
        channel: Notification channel
        message: Notification message
    
    Returns:
        True if duplicate, False otherwise
    """
    # First check by external_id (provided by client)
    existing = db.query(models.Notification).filter(
        models.Notification.external_id == external_id
    ).first()
    
    if existing:
        logger.info(f"Duplicate found by external_id: {external_id}")
        return True
    
    # Then check by content hash (defensive check)
    idempotency_key = generate_idempotency_key(channel, recipient_id, message)
    
    # Check in Redis first (fast)
    redis_client = get_redis_client()
    if redis_client:
        redis_key = f"idempotency:{idempotency_key}"
        if redis_client.exists(redis_key):
            logger.info(f"Duplicate found in Redis: {idempotency_key}")
            return True
    
    # Check in database (slower but definitive)
    # Look for same message to same recipient in last 24 hours
    time_threshold = datetime.now() - timedelta(hours=24)
    
    existing = db.query(models.Notification).filter(
        models.Notification.recipient_id == recipient_id,
        models.Notification.channel == channel,
        models.Notification.message == message,
        models.Notification.created_at >= time_threshold
    ).first()
    
    if existing:
        logger.info(f"Duplicate found in database: {idempotency_key}")
        
        # Cache in Redis for faster future checks
        if redis_client:
            redis_key = f"idempotency:{idempotency_key}"
            redis_client.setex(redis_key, 86400, "1")  # 24 hours
        
        return True
    
    # Not a duplicate
    return False


def rate_limit_check(
    db: Session,
    recipient_id: str,
    channel: str,
    limit: int = 100,
    window_minutes: int = 60
) -> bool:
    """
    Check if a recipient has exceeded rate limits.
    
    Args:
        db: Database session
        recipient_id: Recipient ID
        channel: Notification channel
        limit: Maximum number of notifications per window
        window_minutes: Time window in minutes
    
    Returns:
        True if within limits, False if exceeded
    """
    # Check Redis first (fast)
    redis_client = get_redis_client()
    if redis_client:
        redis_key = f"ratelimit:{recipient_id}:{channel}"
        current_count = redis_client.get(redis_key)
        
        if current_count:
            current_count = int(current_count)
            if current_count >= limit:
                logger.warning(f"Rate limit exceeded for {recipient_id} on {channel}: {current_count}/{limit}")
                return False
        
        # Increment counter
        pipeline = redis_client.pipeline()
        pipeline.incr(redis_key)
        pipeline.expire(redis_key, window_minutes * 60)
        pipeline.execute()
    
    # Also track in database for analytics
    window_start = datetime.now()
    window_end = window_start + timedelta(minutes=window_minutes)
    
    rate_limit = db.query(models.RateLimit).filter(
        models.RateLimit.recipient_id == recipient_id,
        models.RateLimit.channel == channel,
        models.RateLimit.window_end > window_start
    ).first()
    
    if rate_limit:
        if rate_limit.count >= limit:
            logger.warning(f"Database rate limit exceeded for {recipient_id} on {channel}")
            return False
        rate_limit.count += 1
    else:
        rate_limit = models.RateLimit(
            recipient_id=recipient_id,
            channel=channel,
            count=1,
            window_start=window_start,
            window_end=window_end
        )
        db.add(rate_limit)
    
    db.commit()
    return True


def validate_phone_number(phone_number: str) -> bool:
    """
    Validate phone number format.
    
    Args:
        phone_number: Phone number to validate
    
    Returns:
        True if valid, False otherwise
    """
    # Simple validation - in production, use a proper library
    import re
    pattern = r'^\+?[1-9]\d{1,14}$'  # E.164 format
    return bool(re.match(pattern, phone_number))


def validate_email(email: str) -> bool:
    """
    Validate email address format.
    
    Args:
        email: Email address to validate
    
    Returns:
        True if valid, False otherwise
    """
    import re
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))


def format_error_response(
    error: str,
    detail: Optional[str] = None,
    code: Optional[str] = None
) -> Dict[str, Any]:
    """
    Format error response consistently.
    
    Args:
        error: Error message
        detail: Detailed error description
        code: Error code
    
    Returns:
        Formatted error dictionary
    """
    return {
        "error": error,
        "detail": detail,
        "code": code,
        "timestamp": datetime.now().isoformat()
    }


def retry_with_backoff(
    func,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0
):
    """
    Retry a function with exponential backoff.
    
    Args:
        func: Function to retry
        max_retries: Maximum number of retries
        base_delay: Base delay in seconds
        max_delay: Maximum delay in seconds
    
    Returns:
        Function result
    
    Raises:
        Exception: If all retries fail
    """
    import time
    import random
    
    for attempt in range(max_retries + 1):
        try:
            return func()
        except Exception as e:
            if attempt == max_retries:
                logger.error(f"All {max_retries} retries failed: {e}")
                raise
            
            # Calculate delay with exponential backoff and jitter
            delay = min(base_delay * (2 ** attempt), max_delay)
            jitter = random.uniform(0, delay * 0.1)
            total_delay = delay + jitter
            
            logger.warning(f"Attempt {attempt + 1} failed: {e}. Retrying in {total_delay:.2f}s")
            time.sleep(total_delay)


def sanitize_message(message: str, max_length: int = 1600) -> str:
    """
    Sanitize notification message.
    
    Args:
        message: Original message
        max_length: Maximum allowed length
    
    Returns:
        Sanitized message
    """
    # Trim to max length
    if len(message) > max_length:
        message = message[:max_length]
    
    # Remove control characters (except newlines and tabs)
    import re
    message = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', message)
    
    return message.strip()