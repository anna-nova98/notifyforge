from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
import httpx
import logging
from datetime import datetime

from src.models import NotificationChannel
from src.config import settings

logger = logging.getLogger(__name__)


class ProviderResult:
    """Result from a provider send operation."""
    
    def __init__(
        self,
        success: bool,
        message_id: Optional[str] = None,
        response: Optional[str] = None,
        error: Optional[str] = None
    ):
        self.success = success
        self.message_id = message_id
        self.response = response
        self.error = error


class BaseProvider(ABC):
    """Base class for notification providers."""
    
    @abstractmethod
    def send(
        self,
        recipient: str,
        message: str,
        subject: Optional[str] = None
    ) -> ProviderResult:
        """Send a notification."""
        pass
    
    @abstractmethod
    def get_status(self, message_id: str) -> ProviderResult:
        """Get the status of a sent notification."""
        pass


class MockSMSProvider(BaseProvider):
    """Mock SMS provider for testing."""
    
    def send(
        self,
        recipient: str,
        message: str,
        subject: Optional[str] = None
    ) -> ProviderResult:
        """Send an SMS message."""
        try:
            # Simulate API call
            logger.info(f"Mock SMS sent to {recipient}: {message[:50]}...")
            
            # Generate mock message ID
            import uuid
            message_id = f"sms_{uuid.uuid4().hex[:16]}"
            
            # Simulate random failures (10% failure rate for testing)
            import random
            if random.random() < 0.1:
                return ProviderResult(
                    success=False,
                    error="Mock provider: Network timeout"
                )
            
            return ProviderResult(
                success=True,
                message_id=message_id,
                response="Mock SMS provider: Message accepted for delivery"
            )
            
        except Exception as e:
            logger.error(f"Mock SMS provider error: {e}")
            return ProviderResult(
                success=False,
                error=str(e)
            )
    
    def get_status(self, message_id: str) -> ProviderResult:
        """Get SMS delivery status."""
        try:
            # Simulate status check
            import random
            statuses = ["delivered", "sent", "failed"]
            status = random.choice(statuses)
            
            return ProviderResult(
                success=status == "delivered",
                message_id=message_id,
                response=f"Mock status: {status}"
            )
            
        except Exception as e:
            logger.error(f"Mock SMS status check error: {e}")
            return ProviderResult(
                success=False,
                error=str(e)
            )


class MockEmailProvider(BaseProvider):
    """Mock Email provider for testing."""
    
    def send(
        self,
        recipient: str,
        message: str,
        subject: Optional[str] = None
    ) -> ProviderResult:
        """Send an email message."""
        try:
            # Simulate API call
            logger.info(f"Mock Email sent to {recipient} (subject: {subject}): {message[:50]}...")
            
            # Generate mock message ID
            import uuid
            message_id = f"email_{uuid.uuid4().hex[:16]}"
            
            # Simulate random failures (5% failure rate for testing)
            import random
            if random.random() < 0.05:
                return ProviderResult(
                    success=False,
                    error="Mock provider: SMTP server unavailable"
                )
            
            return ProviderResult(
                success=True,
                message_id=message_id,
                response="Mock Email provider: Message queued for delivery"
            )
            
        except Exception as e:
            logger.error(f"Mock Email provider error: {e}")
            return ProviderResult(
                success=False,
                error=str(e)
            )
    
    def get_status(self, message_id: str) -> ProviderResult:
        """Get email delivery status."""
        try:
            # Simulate status check
            import random
            statuses = ["delivered", "sent", "failed", "opened"]
            status = random.choice(statuses)
            
            return ProviderResult(
                success=status in ["delivered", "opened"],
                message_id=message_id,
                response=f"Mock status: {status}"
            )
            
        except Exception as e:
            logger.error(f"Mock Email status check error: {e}")
            return ProviderResult(
                success=False,
                error=str(e)
            )


class HTTPProvider(BaseProvider):
    """HTTP-based provider for real integrations."""
    
    def __init__(self, base_url: str, api_key: Optional[str] = None):
        self.base_url = base_url
        self.api_key = api_key
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def send(
        self,
        recipient: str,
        message: str,
        subject: Optional[str] = None
    ) -> ProviderResult:
        """Send notification via HTTP API."""
        try:
            headers = {}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            
            payload = {
                "to": recipient,
                "message": message,
                "timestamp": datetime.now().isoformat()
            }
            
            if subject:
                payload["subject"] = subject
            
            response = await self.client.post(
                f"{self.base_url}/send",
                json=payload,
                headers=headers
            )
            
            response.raise_for_status()
            data = response.json()
            
            return ProviderResult(
                success=True,
                message_id=data.get("message_id"),
                response=data.get("status")
            )
            
        except httpx.RequestError as e:
            logger.error(f"HTTP provider request error: {e}")
            return ProviderResult(
                success=False,
                error=f"Request error: {str(e)}"
            )
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP provider status error: {e}")
            return ProviderResult(
                success=False,
                error=f"HTTP error {e.response.status_code}: {e.response.text}"
            )
        except Exception as e:
            logger.error(f"HTTP provider error: {e}")
            return ProviderResult(
                success=False,
                error=str(e)
            )
    
    async def get_status(self, message_id: str) -> ProviderResult:
        """Get delivery status via HTTP API."""
        try:
            headers = {}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            
            response = await self.client.get(
                f"{self.base_url}/status/{message_id}",
                headers=headers
            )
            
            response.raise_for_status()
            data = response.json()
            
            return ProviderResult(
                success=data.get("status") == "delivered",
                message_id=message_id,
                response=data.get("status")
            )
            
        except httpx.RequestError as e:
            logger.error(f"HTTP provider status request error: {e}")
            return ProviderResult(
                success=False,
                error=f"Request error: {str(e)}"
            )
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP provider status HTTP error: {e}")
            return ProviderResult(
                success=False,
                error=f"HTTP error {e.response.status_code}: {e.response.text}"
            )
        except Exception as e:
            logger.error(f"HTTP provider status error: {e}")
            return ProviderResult(
                success=False,
                error=str(e)
            )
    
    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()


# Provider registry
_providers = {
    NotificationChannel.SMS: MockSMSProvider(),
    NotificationChannel.EMAIL: MockEmailProvider(),
}


def get_provider(channel: NotificationChannel) -> BaseProvider:
    """
    Get provider for the specified channel.
    
    Args:
        channel: Notification channel
    
    Returns:
        Provider instance
    """
    provider = _providers.get(channel)
    if not provider:
        raise ValueError(f"No provider registered for channel {channel}")
    return provider


def register_provider(channel: NotificationChannel, provider: BaseProvider):
    """
    Register a provider for a channel.
    
    Args:
        channel: Notification channel
        provider: Provider instance
    """
    _providers[channel] = provider
    logger.info(f"Registered provider for channel {channel}: {provider.__class__.__name__}")


def get_available_channels() -> list:
    """Get list of available notification channels."""
    return list(_providers.keys())