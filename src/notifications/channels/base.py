"""Base abstractions for notification channels."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class RenderedMessage:
    recipient: str              # email address or phone number
    body: str
    subject: str | None = None  # email uses subject; SMS does not


@dataclass(frozen=True)
class DeliveryResult:
    provider_message_id: str


class NotificationChannel(ABC):
    @abstractmethod
    def send(self, message: RenderedMessage) -> DeliveryResult:
        """Send one rendered message. Raise if delivery fails."""