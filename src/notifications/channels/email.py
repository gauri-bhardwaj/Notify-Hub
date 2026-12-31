import hashlib
import smtplib
from email.message import EmailMessage

from src.config import SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_SENDER, SMTP_USER
from src.notifications.channels.base import (
    DeliveryResult,
    NotificationChannel,
    RenderedMessage,
)


class EmailChannel(NotificationChannel):
    def send(self, message: RenderedMessage) -> DeliveryResult:
        email = EmailMessage()
        email["From"] = SMTP_SENDER
        email["To"] = message.recipient
        email["Subject"] = message.subject or "(no subject)"
        email.set_content(message.body)

        with smtplib.SMTP(host=SMTP_HOST, port=SMTP_PORT, timeout=10) as smtp:
            if SMTP_USER and SMTP_PASSWORD:
                smtp.starttls()
                smtp.login(SMTP_USER, SMTP_PASSWORD)
            smtp.send_message(email)

        # SMTP has no message id of its own; derive a stable one from content
        digest = hashlib.sha256(
            f"{message.recipient}|{message.subject}|{message.body}".encode()
        ).hexdigest()[:16]
        return DeliveryResult(provider_message_id=f"smtp-{digest}")