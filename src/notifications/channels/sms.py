"""SMS notification channel."""
from src.notifications.channels.base import (
    DeliveryResult,
    NotificationChannel,
    RenderedMessage,
)


class SmsChannel(NotificationChannel):
    def send(self, message: RenderedMessage) -> DeliveryResult:
        raise NotImplementedError("SMS provider not implemented yet")