"""Email notification channel."""
from src.notifications.channels.base import (
    DeliveryResult,
    NotificationChannel,
    RenderedMessage,
)


class EmailChannel(NotificationChannel):
    def send(self, message: RenderedMessage) -> DeliveryResult:
        raise NotImplementedError("SMTP delivery not implemented yet")