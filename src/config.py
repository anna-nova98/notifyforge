from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql://notification_user:notification_pass@localhost:5432/notification_db"
    
    # Redis
    redis_url: str = "redis://localhost:6379/0"
    
    # Kafka
    kafka_bootstrap_servers: str = "localhost:9093"
    kafka_notification_topic: str = "notifications"
    kafka_priority_topic: str = "priority_notifications"
    
    # Application
    app_name: str = "Notification Service"
    debug: bool = False
    log_level: str = "INFO"
    
    # External providers (mock)
    sms_provider_url: str = "http://mock-sms-provider:8080"
    email_provider_url: str = "http://mock-email-provider:8080"
    
    # Retry settings
    max_retry_attempts: int = 3
    retry_delay_seconds: int = 5
    
    class Config:
        env_file = ".env"


settings = Settings()