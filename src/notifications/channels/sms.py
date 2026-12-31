import httpx

from src.config import SMS_PROVIDER_URL
from src.notifications.channels.base import (
    DeliveryResult,
    NotificationChannel,
    RenderedMessage,
)


class SmsDeliveryError(Exception):
    """The SMS provider rejected or failed the request."""


class SmsChannel(NotificationChannel):
    def send(self, message: RenderedMessage) -> DeliveryResult:
        try:
            response = httpx.post(
                SMS_PROVIDER_URL,
                json={"to": message.recipient, "body": message.body},
                timeout=10,
            )
        except httpx.HTTPError as exc:
            raise SmsDeliveryError(f"SMS provider unreachable: {exc}") from exc

        if response.status_code != 200:
            raise SmsDeliveryError(
                f"SMS provider returned {response.status_code}: {response.text}"
            )

        message_id = response.json().get("message_id")
        if not message_id:
            raise SmsDeliveryError("SMS provider response missing message_id")

        return DeliveryResult(provider_message_id=message_id)